#!/usr/bin/env python3
"""USB-driven Revision D bench loopback. Requires physical DB9 pins 2-3 linked.

Never sends arm, disarm, reset, bootsel or firmware updates. Requires the bench
image already disarmed, checks every response, and leaves the UART at 9600.
Linux + pyserial; run only with CPC/external serial devices disconnected.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import re
import subprocess
import termios
import time

import serial
from serial.tools import list_ports


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Bench:
    def __init__(self, port, record, version='0.4.0'):
        self.serial = port
        self.record = record
        self.started = time.monotonic()
        self.baseline = None
        self.version = version

    def command(self, command):
        # Intentionally narrow command set: no route to bus arming or reset.
        require(command in ('status', 'clear', 'rx') or
                re.fullmatch(r'baud \d+|tx [0-9A-F ]+', command), 'Command not permitted')
        require(len(command) < 160, 'Console command exceeds input buffer')
        self.serial.write(command.encode('ascii') + b'\r')
        self.serial.flush()
        deadline = time.monotonic() + 3
        raw = bytearray()
        while time.monotonic() < deadline:
            raw.extend(self.serial.read(max(1, self.serial.in_waiting)))
            if raw.endswith(b'\n') and (command != 'status' or b'GPIO=' in raw):
                break
        text = raw.decode('ascii', errors='backslashreplace').strip()
        self.record['commands'].append({'elapsed_s': round(time.monotonic()-self.started, 6),
                                        'command': command, 'reply': text})
        require(raw.endswith(b'\n'), f'Incomplete/timed-out USB response to {command}: {text!r}')
        return text

    def status(self):
        text = self.command('status')
        require(text.startswith(f'PICOTRON/232/W {self.version} bench;'), 'Unexpected firmware/image')
        if 'mode=' in text:
            require('mode=rs232 baud=' in text, 'Select mode rs232 before bench serial tests')
        pattern = (r'ready=(\d+) armed=(\d+) requested=(\d+) fault=(\d+) wd_boot=(\d+) led=(\d+)',
                   r'baud=(\d+) actual=(\d+) pending=(\d+) RX=(\d+) TX=(\d+) reads=(\d+) writes=(\d+) aborts=(\d+) resets=(\d+)',
                   r'dropped RX=(\d+) TX=(\d+) replies=(\d+) UART_errors=(\d+) unsupported=(\d+)',
                   r'GPIO=([0-9A-Fa-f]+) \(/RESET=(\d+) /IORQ=(\d+) READY=(\d+) /WAIT_EN=(\d+) /OE=(\d+)\)')
        matches = [re.search(p, text) for p in pattern]
        require(all(matches), 'Malformed status response')
        first, rates, errors = [tuple(map(int, m.groups())) for m in matches[:3]]
        require(first == (1, 0, 0, 0, 0, 1), f'Unexpected startup/arm/fault state: {first}')
        require(matches[3].groups()[-2:] == ('1', '1'), 'WAIT or data bus not released')
        require(rates[5:8] == (0, 0, 0), 'Unexpected CPC activity')
        if self.baseline is None: self.baseline = errors
        require(errors == self.baseline == (0, 0, 0, 0, 0), f'Error/drop counters: {errors}')
        return {'baud': rates[0], 'actual': rates[1], 'pending': rates[2],
                'rx': rates[3], 'tx': rates[4], 'errors': errors, 'raw': text}

    def baud(self, rate):
        require(self.command(f'baud {rate}') == 'Baud change queued', 'Baud command rejected')
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            status = self.status()
            if status['baud'] == rate and status['pending'] == 0:
                # SDK reports the integer floor, e.g. 299 for ~299.99994 baud.
                divider = 8*125000000//rate + 1
                denominator = 64*(divider >> 7) + ((divider & 127) >> 1)
                realized = 4*125000000/denominator
                require(status['actual'] == 4*125000000//denominator,
                        'Unexpected reported UART divisor')
                require(abs(realized-rate)/rate < .001, 'Unexpected UART divisor error')
                return status
            time.sleep(.01)
        raise RuntimeError('Baud change failed to complete')

    def clear(self):
        require(self.command('clear') == 'RX cleared', 'RX clear rejected')

    def transfer(self, data, rate):
        require(0 < len(data) <= 4096, 'Transfer exceeds receive capacity')
        before = self.status()
        require(before['rx'] == before['tx'] == 0, 'Queues not empty before transfer')
        start = time.monotonic()
        for offset in range(0, len(data), 48):
            part = data[offset:offset+48]
            reply = self.command('tx ' + part.hex(' ').upper())
            require(reply == f'Queued {len(part)} bytes', f'TX rejected: {reply}')
        deadline = start + len(data)*10/rate + 4
        while time.monotonic() < deadline:
            state = self.status()
            require(state['rx'] <= len(data), 'Unexpected excess received bytes')
            if state['rx'] == len(data) and state['tx'] == 0: break
            time.sleep(min(.05, len(data)*10/rate/10))
        else: raise RuntimeError(f'Loopback timeout: wanted {len(data)}, got {state}')
        result = bytearray()
        while len(result) < len(data):
            reply = self.command('rx')
            require(re.fullmatch(r'[0-9A-F]{2}(?: [0-9A-F]{2})*', reply) is not None,
                    f'Malformed/empty USB RX dump: {reply!r}')
            part = bytes.fromhex(reply)
            expected_count = min(128, len(data)-len(result))
            require(len(part) == expected_count,
                    f'USB dump length {len(part)} != {expected_count}; serial RX count had matched')
            result.extend(part)
        require(result == data, 'Loopback data mismatch')
        state = self.status()
        require(state['rx'] == state['tx'] == 0, 'Residual data after transfer')
        return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                'elapsed_s': round(time.monotonic()-start, 3), 'actual_baud': state['actual']}


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--port', default='/dev/ttyACM0')
    parser.add_argument('--serial-number', required=True, help='Expected Pico USB serial number')
    parser.add_argument('--version', default='0.4.0', help='Expected bench firmware version')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    require(not args.output.exists(), 'Output already exists; select a new report path')
    ports = [p for p in list_ports.comports() if p.device == args.port]
    require(len(ports) == 1 and (ports[0].vid, ports[0].pid, ports[0].serial_number) ==
            (0x2e8a, 0x000a, args.serial_number), 'Device identity mismatch')
    require(subprocess.run(['fuser', args.port], capture_output=True).returncode == 1,
            'Port busy or ownership check failed; close Minicom')
    record = {'started_utc': datetime.now(timezone.utc).isoformat(),
              'firmware': f'PICOTRON/232/W {args.version} bench',
              'setup': 'Owner-fitted DB9 pins 2-3 link, USB power, CPC disconnected',
              'result': 'INCOMPLETE', 'tests': [], 'commands': []}
    try:
        with serial.Serial(args.port, 115200, timeout=.02, write_timeout=1,
                           xonxoff=False, rtscts=False, dsrdtr=False, exclusive=True) as port:
            fcntl.ioctl(port.fileno(), termios.TIOCEXCL)
            time.sleep(.2)
            port.write(b'\x08' * 256 + b'\r'); port.flush()
            time.sleep(.1); port.reset_input_buffer()
            bench = Bench(port, record, args.version)
            record['initial_status'] = bench.status()
            print('CONNECTED: bench firmware, CPC bus disabled, counters zero', flush=True)
            try:
                bench.baud(300); bench.clear()
                print('LED VISIBILITY: three 0.8-second bursts at 300 baud, separated by idle gaps', flush=True)
                for i in range(3):
                    result = bench.transfer(bytes(24), 300)
                    record['tests'].append({'name': f'visible-traffic-{i+1}', 'baud': 300, **result})
                    time.sleep(.7)
                for rate in (300, 2400, 9600, 19200, 31250, 38400, 57600, 115200):
                    bench.baud(rate); bench.clear()
                    result = bench.transfer(bytes(range(256)), rate)
                    record['tests'].append({'name': 'all-byte-values', 'baud': rate, **result})
                    print(f'PASS: all 256 byte values at {rate} baud (divider {result["actual_baud"]})', flush=True)
                # Fill the whole ring, drain it, then wrap its indices repeatedly.
                result = bench.transfer(bytes(range(256))*16, 115200)
                record['tests'].append({'name': 'full-4096-byte-RX-ring', 'baud': 115200, **result})
                print('PASS: full 4096-byte RX ring; exact data, no drops', flush=True)
                for i in range(16):
                    data = bytes(((j*73 + i*17) ^ (j >> 8)) & 255 for j in range(2048))
                    result = bench.transfer(data, 115200)
                    record['tests'].append({'name': f'repeated-transfer-{i+1}', 'baud': 115200, **result})
                    if i % 4 == 3: print(f'PASS: {(i+1)*2048} repeated-transfer bytes at 115200', flush=True)
                # Invalid console commands must not queue a prefix or change speed.
                require(bench.command('tx 00 1 02') ==
                        'Use tx 00 55 AA FF (two hex digits per byte)', 'Invalid TX not rejected')
                require(bench.command('rx') == 'RX empty', 'Invalid TX emitted partial data')
                require(bench.command('baud 230400') == 'Unsupported baud', 'Unsupported baud accepted')
                require(bench.status()['baud'] == 115200, 'Rejected baud changed UART speed')
                record['tests'].append({'name': 'invalid-command-rejection', 'result': 'PASS'})
                record['result'] = 'PASS'
            finally:
                # Restore the previously used bench rate; never reset or arm the board.
                bench.baud(9600)
                record['final_status'] = bench.status()
            print('COMPLETE: PASS; zero errors/drops; UART restored to 9600; CPC bus disabled', flush=True)
    except Exception as error:
        record['result'] = 'FAIL'
        record['error'] = str(error)
        raise
    finally:
        record['finished_utc'] = datetime.now(timezone.utc).isoformat()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(record, indent=2) + '\n')


if __name__ == '__main__': main()
