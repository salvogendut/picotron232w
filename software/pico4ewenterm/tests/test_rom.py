#!/usr/bin/env python3
"""Load the shipped DSK via actual CPC ROMs; exercise menu and terminal paths."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]

def build(emulator,binary,rs232_only=False):
    make=(emulator/'Makefile').read_text().replace('\\\n',' ')
    objects=re.search(r'^am_1984_OBJECTS = (.*)$',make,re.M)[1].replace('$(OBJEXT)','o').split()
    objects=[str(emulator/p) for p in objects if '1984-usifac.' not in p]
    fw=REPO/'firmware/pico-w/src'
    flags=['-DPICOTRON_RS232_ONLY=1'] if rs232_only else []
    subprocess.run(['cc',*flags,'-std=c11','-O2','-I'+str(emulator/'src'),'-I'+str(fw),str(ROOT/'tests/rom_bridge.c'),str(fw/'protocol.c'),str(fw/'perrynet.c'),*objects,'-Wl,--wrap=kbd_read_row','-l:libSDL3.so.0','-lcairo','-lm','-o',str(binary)],check=True)

def case(emulator,binary,folder,model,scenario):
    folder.mkdir();rom=emulator/'roms';config=folder/'config'
    basic={464:'BASIC_1.0.ROM',664:'BASIC_664.ROM',6128:'BASIC_1.1.ROM'}[model]
    amsdos='AMSDOS_664.ROM' if model==664 else 'AMSDOS.ROM'
    config.write_text(f'[machine]\nmodel={model}\n[hardware]\nusifac=true\nm4=false\nnet4cpc=false\nperryfi=false\nroms_board=false\n[display]\nscale=1\nfullscreen=false\n[roms]\nbasic={rom/basic}\nos={rom/f"OS_{model}.ROM"}\namsdos={rom/amsdos}\n')
    log=(folder/'log.txt').open('w+')
    env=dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',XDG_CONFIG_HOME=str(folder),PICO4_SCENARIO=scenario)
    proc=subprocess.Popen([str(binary),'--config='+str(config),'--dd1','--rom-os='+str(rom/f'OS_{model}.ROM'),'--rom-slot=0:'+str(rom/basic),'--rom-slot=7:'+str(rom/amsdos),'--disk-a='+str(ROOT/'dist/PICO4EWN.DSK'),'--kbd-pty','--exit-after=8000'],stdout=log,stderr=log,env=env)
    fd=None;transcript=bytearray();cursor=0
    try:
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            log.seek(0);match=re.search(r'kbd PTY: (/dev/pts/\d+)',log.read())
            if match:fd=os.open(match[1],os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK);break
            if proc.poll() is not None:break
            time.sleep(.02)
        assert fd is not None,'No keyboard PTY'
        def wait(text,seconds=40):
            nonlocal cursor
            pattern=b''.join(re.escape(bytes([b]))+b'+' for b in text.encode())
            until=time.monotonic()+seconds
            while time.monotonic()<until:
                match=re.search(pattern,bytes(transcript[cursor:]))
                if match:cursor+=match.end();return
                if select.select([fd],[],[],.05)[0]:
                    try:transcript.extend(os.read(fd,65536))
                    except BlockingIOError:pass
                if proc.poll() is not None:break
            raise AssertionError(f'Waiting for {text}: {transcript.decode("latin1")}')
        def send(s):os.write(fd,s.encode('ascii'))
        def wait_log(text,seconds=15):
            until=time.monotonic()+seconds
            while time.monotonic()<until:
                log.seek(0)
                if text in log.read():return
                if proc.poll() is not None:break
                time.sleep(.02)
            raise AssertionError('Missing backend event: '+text)
        wait('Ready');send('RUN"PICO4EWN"\n')
        if scenario=='absent':
            wait('PerryNet HELLO failed',65);wait('Back to BASIC.');wait('Ready')
        else:
            wait('Q Quit')
            if scenario=='retry':send('r');wait('IP 192.0.2.20');wait('Q Quit')
            if scenario=='session-fast':send('f');wait('Bus speed: Fast');wait('Q Quit')
            if scenario in ('session','session-fast','connect-fail'):
                send('c');wait('blank cancels): ');send('example.com:23\n')
                if scenario.startswith('session'):wait('Disconnected.',60)
                else:wait('PerryNet error 7')
                wait('Q Quit')
            if scenario.startswith('serial'):
                send('t');wait('Q Back to Wi-Fi')
                if scenario=='serial-fast':
                    send('7');wait('Baud: 115200');wait('Q Back to Wi-Fi')
                    send('enf');wait('Bus speed: Fast');wait('Q Back to Wi-Fi')
                send('c')
                if scenario=='serial-fail':wait('RS232 baud acknowledgement failed')
                else:
                    wait_log('PICO4_TEST UART_BAUD')
                    send('hi\n')
                    wait('Disconnected.')
                wait('Q Back to Wi-Fi');send('q');wait('Q Quit')
            send('q');wait('Back to BASIC.');wait('Ready')
        log.seek(0);observed=log.read()
        if scenario!='absent':assert 'PICO4_TEST CONTROL 32' in observed,observed
        if scenario.startswith('session'):
            for s in ['OPEN','PULL_256','TELNET 251 31','TELNET 250 31','TELNET 251 24','TELNET 250 24','REMOTE_CLOSE']:
                assert 'PICO4_TEST '+s in observed,s+' missing\n'+observed
        if scenario.startswith('serial') and scenario!='serial-fail':
            for s in ['UART_BAUD '+('115200' if scenario=='serial-fast' else '9600'),
                      'UART_RX FF','UART_RX FB','UART_RX FD','UART_RX C0','UART_RX DB',
                      'UART_TX 68','UART_TX 69','UART_TX 0D','UART_ESCAPE']:
                assert 'PICO4_TEST '+s in observed,s+' missing\n'+observed
            assert ('PICO4_TEST UART_TX 0A' in observed)==(scenario=='serial-fast')
            assert 'PICO4_TEST WIFI_JOIN' not in observed
        for problem in ['Memory full','Syntax error','File not found','Bad command']:
            assert problem not in transcript.decode('latin1'),transcript
        return {'model':model,'scenario':scenario,'result':'PASS'}
    except Exception:
        log.seek(0)
        (ROOT/'review'/f'failure-{model}-{scenario}.txt').write_bytes(transcript+log.read().encode())
        raise
    finally:
        if fd is not None:os.close(fd)
        proc.terminate()
        try:proc.wait(timeout=3)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.close()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('emulator',type=Path)
    p.add_argument('--rs232-only',action='store_true',help='Use plain Pico discovery and test serial sessions')
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='pico4-rom-') as td:
        folder=Path(td);binary=folder/'1984-test';build(args.emulator,binary,args.rs232_only)
        cases=[(m,'connected') for m in (464,664,6128)]+[(6128,s) for s in ('retry','session','session-fast','connect-fail','absent')]
        cases += [(464,'serial'),(664,'serial'),(6128,'serial-fast'),(6128,'serial-offline'),(6128,'serial-fail')]
        if args.rs232_only:cases=[item for item in cases if item[1].startswith('serial')]
        def one(item):
            i,(model,scenario)=item
            result=case(args.emulator,binary,folder/str(i),model,scenario);print(result,flush=True);return result
        with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(one,enumerate(cases)))
    report=args.output or ROOT/'review'/('rom-rs232-tests.json' if args.rs232_only else 'rom-tests.json')
    report.write_text(json.dumps({'scope':'CPC ROMs and shipped DSK with production register/SLIP engine and controlled network callbacks; no PIO/RF/electrical validation','disk_sha256':hashlib.sha256((ROOT/'dist/PICO4EWN.DSK').read_bytes()).hexdigest(),'cases':results},indent=2)+'\n')
if __name__=='__main__':main()
