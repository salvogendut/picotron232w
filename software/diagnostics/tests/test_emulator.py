#!/usr/bin/env python3
"""Exercise actual CPC BASIC ROMs in a built 1984 tree with a test port backend.
No emulator checkout is modified; relinking uses its existing native objects.
This checks BASIC + protocol.c, not the RP2040 worker, PIO or physical board.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
VERSION = re.search(r'#define REV_D_VERSION "([^"]+)"',
                    (ROOT/'firmware/pico-w/src/version.h').read_text())[1]


def build(emulator, target, network=False, rs232_only=False):
    make = (emulator/'Makefile').read_text().replace('\\\n', ' ')
    objects = re.search(r'^am_1984_OBJECTS = (.*)$', make, re.M)[1].replace('$(OBJEXT)', 'o').split()
    objects = [str(emulator/p) for p in objects if '1984-usifac.' not in p]
    extra = ['-DPICOTRON_RS232_ONLY=1'] if rs232_only else []
    if network:
        fw = ROOT/'firmware/pico-w'
        extra = ['-DREV_D_NET_TEST', '-I'+str(fw/'tests/net_stubs'),
                 '-I'+str(Path(os.environ['PICO_SDK_PATH'])/'lib/lwip/src/include'),
                 *map(str, [fw/'src/perrynet.c', fw/'src/pn_net.c', fw/'src/tcp_serial.c', fw/'src/pn_store.c', fw/'tests/net_harness.c'])]
    subprocess.run(['cc', *extra, '-std=c11', '-O2', '-DREV_D_AUTOSTART=1', '-I'+str(emulator/'src'),
                    '-I'+str(ROOT/'firmware/pico-w/src'),
                    str(Path(__file__).with_name('emulator_bridge.c')),
                    str(ROOT/'firmware/pico-w/src/protocol.c'), *objects,
                    '-l:libSDL3.so.0', '-lcairo', '-lm', '-o', str(target)], check=True)


def case(emulator, binary, folder, model, scenario, baud=115200, version=VERSION):
    folder.mkdir()
    disk = folder/'DIAG.DSK'
    shutil.copyfile(ROOT/('software/nettest/NETTEST.DSK' if scenario.startswith('network') else 'software/diagnostics/DIAG.DSK'), disk)
    config = folder/'1984.conf'
    config.write_text(f'[machine]\nmodel={model}\n[hardware]\nusifac=true\nm4=false\nnet4cpc=false\nperryfi=false\nroms_board=false\n[display]\nscale=1\nfullscreen=false\n')
    rom = emulator/'roms'
    basic = {464: 'BASIC_1.0.ROM', 664: 'BASIC_664.ROM', 6128: 'BASIC_1.1.ROM'}[model]
    with config.open('a') as f:
        f.write(f'\n[roms]\nbasic={rom/basic}\nos={rom/f"OS_{model}.ROM"}\namsdos={rom/("AMSDOS_664.ROM" if model == 664 else "AMSDOS.ROM")}\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy',
               XDG_CONFIG_HOME=str(folder), REV_D_SCENARIO=scenario, REV_D_INITIAL_BAUD=str(baud))
    log = (folder/'emulator.log').open('w+')
    command = [str(binary), '--config='+str(config), '--dd1',
               '--rom-os='+str(rom/f'OS_{model}.ROM'), '--rom-slot=0:'+str(rom/basic),
               '--rom-slot=7:'+str(rom/('AMSDOS_664.ROM' if model == 664 else 'AMSDOS.ROM')),
               '--disk-a='+str(disk), '--kbd-pty', '--exit-after=6000']
    proc = subprocess.Popen(command, env=env, stdout=log, stderr=log)
    fd = None
    transcript = bytearray()
    try:
        until = time.monotonic()+10
        while time.monotonic() < until:
            log.seek(0)
            match = re.search(r'kbd PTY: (/dev/pts/\d+)', log.read())
            if match:
                fd = os.open(match[1], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
                break
            if proc.poll() is not None: raise AssertionError('emulator exited at startup')
            time.sleep(.02)
        assert fd is not None, 'no keyboard PTY'
        cursor = 0
        def wait(needle, seconds=35):
            nonlocal cursor
            deadline = time.monotonic()+seconds
            while time.monotonic() < deadline:
                data = bytes(transcript[cursor:])
                # The BB5A output hook can see the same character twice when
                # an interrupt precedes instruction execution. Match prompts
                # with the same adjacent-duplicate tolerance as assertions.
                pattern=b''.join(re.escape(bytes([c]))+b'+' for c in needle.encode())
                match=re.search(pattern,data)
                if match:
                    cursor += match.end()
                    return
                if select.select([fd], [], [], .05)[0]:
                    try: transcript.extend(os.read(fd, 65536))
                    except BlockingIOError: pass
                if proc.poll() is not None: break
            raise AssertionError(f'{model}/{scenario}: waiting for {needle!r}; got {transcript.decode("latin1")!r}')
        def send(command): os.write(fd, (command+'\n').encode('ascii'))
        wait('Ready')
        # Load headerless ASCII, save native tokens, discard and reload tokens.
        if scenario.startswith('network'):
            if scenario=='network':
                send('RUN"NETTEST.BAS"')
                wait('PASS: PerryNet HELLO + binary PING + CRC.')
                wait('RS232 selected.'); wait('Ready')
                # First shift crosses &8000. Also check the standard CCITT-FALSE vector.
                send('HI=64:LO=0:V=0:GOSUB 3000:PRINT HEX$(HI,2);HEX$(LO,2)')
                wait('48C4'); wait('Ready')
                send('HI=255:LO=255:FOR J=1 TO 9:V=ASC(MID$("123456789",J,1)):GOSUB 3000:NEXT:PRINT HEX$(HI,2);HEX$(LO,2)')
                wait('29B1'); wait('Ready')
            else:
                send('LOAD"NETTEST.BAS"'); wait('Ready')
            send('SAVE"TOKEN.BAS"'); wait('Ready')
            send('NEW'); wait('Ready')
            token_start = cursor
            send('RUN"TOKEN.BAS"')
            if scenario in ('network-saved', 'network-retry', 'network-failed', 'network-timeout'):
                wait('Y/N?', 90); send('n' if scenario=='network-saved' else 'y')
            wait('RS232 selected.', 90); wait('Ready')
            output=transcript[token_start:].decode('latin1')
            def matches(text):
                return re.search(''.join(re.escape(c)+'+' for c in text),output) is not None
            assert matches('Plain PING'),output
            passed = matches('PASS: PerryNet HELLO + binary PING + CRC.')
            if scenario=='network-partial-ping':
                assert matches('ACK timeout: op=&70 seq= 2') and not passed,output
                assert matches('RX wire bytes: 12  Partial frame bytes: 11  Ignored frames: 0'),output
                assert matches('RX hex: 01 80 02 00 0E 00 00 50 65 72 72'),output
                return {'model':model,'scenario':scenario,'result':'PASS'}
            assert matches('Binary PING (00 C0 DB FF)'),output
            if scenario in ('network-silent-ping','network-lost-escape'):
                assert matches('ACK timeout: op=&70 seq= 3') and not passed,output
                assert matches('RX hex: (none)'),output
                if scenario=='network-silent-ping':
                    assert matches('RX wire bytes: 0  Partial frame bytes: 0  Ignored frames: 0'),output
                else:
                    assert matches('Ignored frames: 1') and matches('Last ignored op=&80 seq= 0'),output
                return {'model':model,'scenario':scenario,'result':'PASS'}
            assert passed,output
            if scenario=='network': assert matches('No loaded SSID'),output
            else: assert matches('Loaded SSID: test-ap'),output
            if scenario=='network-retry':
                assert matches('RETRY CONNECTED') and matches('Successful IP assignments: 1'),output
                assert matches('Connection attempts: 2'),output
            if scenario=='network-failed':
                assert matches('Connection request rejected') and matches('Connection attempts: 2'),output
                assert 'RETRY CONNECTED' not in output,output
            if scenario=='network-timeout':
                assert matches('RETRY TIMEOUT') and matches('Connection attempts: 2'),output
                assert 'RETRY CONNECTED' not in output,output
            if scenario=='network-connected':
                assert matches('Wi-Fi is connected; no USB join is needed.'),output
                assert 'Retry with loaded credentials' not in output,output
            for error in ('Syntax error', 'Overflow', 'Improper argument', 'CRC failed', 'ACK timeout'):
                assert error not in output, output
            return {'model':model,'scenario':scenario,'result':'PASS'}
        send('LOAD"DIAG.BAS"'); wait('Ready')
        send('SAVE"TOKEN.BAS"'); wait('Ready')
        send('NEW'); wait('Ready')
        send('RUN"TOKEN.BAS"'); wait('Test?')
        send('p'); wait('Test?')
        output = transcript.decode('latin1')
        # The firmware text hook may emit a character twice if an interrupt
        # occurs at BB5A before the instruction executes. Tolerate only adjacent
        # duplicate characters in output assertions; source/disk bytes stay exact.
        def seen(needle, output):
            return re.search(''.join(re.escape(c)+'+' for c in needle), output) is not None
        assert seen('&FBD0 = 64464', output) and seen('&FBD1 = 64465', output)
        if scenario in ('absent', 'silent', 'wrong-reply', 'restore-failure'):
            assert 'PASS: compatible' not in output
            expected = {'absent': 'No idle response', 'silent': 'Reply timeout',
                        'wrong-reply': 'Malformed reply', 'restore-failure': 'baud restore FAILED'}[scenario]
            assert seen(expected, output), output
        else:
            assert seen('PASS: compatible serial interface RECOGNIZED', output), output
            assert seen(f'Original baud restored and verified: {baud}', output)
            if scenario == 'old-firmware': assert seen('Firmware has no identity command', output)
            else: assert seen(f'REV:D;FW:{version};IMAGE:cpc;DATA:FBD0;CTRL:FBD1', output)
            send('l'); wait('Y/N?'); send('y'); wait('Test?', 60)
            output = transcript.decode('latin1')
            expected = {'mismatch': 'Mismatch: sent &55 received &54', 'rx-timeout': 'RX timeout at byte &00',
                        'extra': 'Unexpected extra RX data'}.get(scenario, 'PASS: 256-BYTE DB9 LOOPBACK')
            assert seen(expected, output), output
            if scenario in ('mismatch', 'rx-timeout', 'extra'):
                assert 'PASS: 256-BYTE DB9 LOOPBACK' not in output
            assert len(re.findall(''.join(re.escape(c)+'+' for c in f'Original baud restored and verified: {baud}'), output)) >= 3
        send('q'); wait('Ready')
        for error in ('Syntax error', 'Overflow', 'Improper argument', 'Unexpected NEXT', 'Unexpected RETURN'):
            assert error not in transcript.decode('latin1')
        return {'model': model, 'scenario': scenario, 'initial_baud': baud, 'result': 'PASS'}
    finally:
        (folder/'console.txt').write_bytes(transcript)
        if fd is not None: os.close(fd)
        proc.terminate()
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
        log.flush()
        log.close()


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('emulator', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--quick', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--network', action='store_true')
    mode.add_argument('--rs232-only', action='store_true', help='Test the plain Pico CPC firmware')
    args = parser.parse_args()
    emulator = args.emulator.resolve()
    with tempfile.TemporaryDirectory(prefix='rev-d-basic-') as temp:
        folder = Path(temp)
        binary = folder/'1984-test'
        build(emulator, binary, args.network, args.rs232_only)
        version = VERSION
        if args.rs232_only:
            header = (ROOT/'firmware/pico-w/src/version.h').read_text()
            version = re.search(r'#define PICOTRON_RS232_VERSION "([^"]+)"', header)[1]
        cases = [(6128, 'working', 115200)] if args.quick else [
            (464, 'working', 115200), (664, 'working', 300), (6128, 'working', 9600),
            *[(6128, s, 115200) for s in ('working', 'old-firmware', 'absent', 'silent',
                                         'wrong-reply', 'rx-timeout', 'mismatch', 'extra', 'restore-failure')]]
        if args.network:
            cases=[(model, 'network', 115200) for model in (464,664,6128)]
            cases += [(6128, s, 115200) for s in ('network-saved','network-retry','network-failed','network-connected','network-timeout',
                                                  'network-silent-ping','network-lost-escape','network-partial-ping')]
        def run_one(item):
            i, (model, scenario, baud) = item
            try: result = case(emulator, binary, folder/str(i), model, scenario, baud, version)
            except Exception:
                failure = args.output.with_suffix(f'.{model}-{scenario}.failure.txt')
                failure.parent.mkdir(parents=True, exist_ok=True)
                failure.write_text((folder/str(i)/'console.txt').read_text(errors='replace') +
                                   (folder/str(i)/'emulator.log').read_text(errors='replace'))
                raise
            print(result, flush=True)
            return result
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(run_one, enumerate(cases)))
        report = {'scope': 'CPC BASIC ROM execution with production protocol; optional PerryNet callback harness, no RP2040/PIO/electrical simulation',
                  'emulator_commit': subprocess.check_output(['git','-C',str(emulator),'rev-parse','HEAD'],text=True).strip(),
                  'basic_sha256': hashlib.sha256((ROOT/('software/nettest/NETTEST.BAS' if args.network else 'software/diagnostics/DIAG.BAS')).read_bytes()).hexdigest(),
                  'disk_sha256': hashlib.sha256((ROOT/('software/nettest/NETTEST.DSK' if args.network else 'software/diagnostics/DIAG.DSK')).read_bytes()).hexdigest(),
                  'cases': results}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__': main()
