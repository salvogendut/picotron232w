#!/usr/bin/env python3
"""Repeat passive Wi-Fi scans on a disarmed Revision D bench image.

Linux + pyserial. CPC and external serial devices must be disconnected.
No association, credentials, arming, reset or flashing. Reports omit SSIDs.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import re
import subprocess
import termios
import time

import serial
from serial.tools import list_ports
from hardware_loopback import Bench, require


class WifiBench(Bench):
    def command(self, command):
        require(command in ('status', 'wifi status', 'wifi scan'), 'Command not permitted')
        self.serial.write(command.encode('ascii') + b'\r')
        deadline = time.monotonic() + (20 if command == 'wifi scan' else 3)
        raw = bytearray()
        while time.monotonic() < deadline:
            raw.extend(self.serial.read(max(1, self.serial.in_waiting)))
            require(len(raw) < 32768, 'Unexpectedly large console response')
            if raw.endswith(b'\n') and (
                    command == 'status' and b'GPIO=' in raw or
                    command == 'wifi status' and (b'WIFI state=' in raw if self.version != '0.2.0' else b'radio=off' in raw) or
                    command == 'wifi scan' and re.search(rb'WIFI scan (complete|failed):', raw)):
                break
        text = raw.decode('ascii').strip()
        # Only redacted responses go into the persistent test record.
        redacted = re.sub(r'(?m)(^AP \d+ channel=\d+ rssi=-?\d+ ssid=)"[^\r\n]*"',
                          r'\1"<omitted>"', text)
        self.record['commands'].append({'command': command, 'reply': redacted})
        require(raw.endswith(b'\n'), f'Incomplete/timed-out response to {command}')
        return text

    def wifi_status(self):
        lines = self.command('wifi status').splitlines()
        if self.version != '0.2.0':
            require(len(lines) == 2 and lines[1] == 'WIFI state=off link=0 join_error=0 radio=off',
                    'Wi-Fi radio active, join error, or malformed connection status')
        match = re.fullmatch(r'WIFI scans=(\d+) last=(not-run|complete|failed) aps=(\d+) '
                             r'omitted=(\d+) error=(-?\d+) elapsed_ms=(\d+) radio=off',
                             lines[0])
        require(match is not None, 'Malformed Wi-Fi status')
        values = match.groups()
        return dict(zip(('scans', 'last', 'aps', 'omitted', 'error', 'elapsed_ms'),
                        (int(values[0]), values[1], *map(int, values[2:]))))


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--port', default='/dev/ttyACM0')
    parser.add_argument('--serial-number', required=True)
    parser.add_argument('--version', default='0.4.0')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    require(not args.output.exists(), 'Output already exists')
    ports = [p for p in list_ports.comports() if p.device == args.port]
    require(len(ports) == 1 and (ports[0].vid, ports[0].pid, ports[0].serial_number) ==
            (0x2e8a, 0x000a, args.serial_number), 'Device identity mismatch')
    require(subprocess.run(['fuser', args.port], capture_output=True).returncode == 1,
            'Port busy or ownership check failed; close Minicom')
    record = {'started_utc': datetime.now(timezone.utc).isoformat(),
              'firmware': f'rev-D {args.version} bench', 'result': 'INCOMPLETE',
              'setup': 'USB power only; CPC disconnected; diode fitment not measured by script',
              'network_names': 'omitted; BSSIDs not exposed by console',
              'tests': [], 'commands': []}
    try:
        with serial.Serial(args.port, 115200, timeout=.02, write_timeout=1,
                           exclusive=True) as port:
            fcntl.ioctl(port.fileno(), termios.TIOCEXCL)
            time.sleep(.2)
            port.write(b'\x08'*256 + b'\r')
            time.sleep(.1); port.reset_input_buffer()
            bench = WifiBench(port, record, args.version)
            record['initial_status'] = bench.status()
            initial_scan_count = bench.wifi_status()['scans']
            print('CONNECTED: correct bench image, bus disabled, no faults', flush=True)
            for index in range(3):
                reply = bench.command('wifi scan')
                complete = re.search(r'WIFI scan complete: aps=(\d+) omitted=(\d+) '
                                     r'error=0 elapsed_ms=(\d+) radio=off$', reply)
                require(complete is not None, 'Wi-Fi scan failed or did not finish')
                count, omitted, elapsed = map(int, complete.groups())
                aps = [tuple(map(int, m)) for m in re.findall(
                    r'(?m)^AP (\d+) channel=(\d+) rssi=(-?\d+) ssid="[^\r\n]*"\r?$', reply)]
                require(0 < count == len(aps) <= 64, 'No APs detected or AP count mismatch')
                require([a[0] for a in aps] == list(range(1, count+1)), 'AP numbering mismatch')
                require(all(1 <= a[1] <= 14 and -127 <= a[2] <= 0 for a in aps), 'Invalid AP fields')
                require([a[2] for a in aps] == sorted((a[2] for a in aps), reverse=True),
                        'APs not sorted by signal strength')
                wifi = bench.wifi_status()
                require(wifi == dict(scans=initial_scan_count+index+1, last='complete',
                                     aps=count, omitted=omitted, error=0, elapsed_ms=elapsed),
                        'Stored scan status mismatch')
                bench.status()
                record['tests'].append({'scan': index+1, **wifi,
                                        'channels': sorted(set(a[1] for a in aps)),
                                        'rssi_dbm': [a[2] for a in aps]})
                print(f'PASS scan {index+1}: {count} APs, {elapsed} ms; radio off, bus disabled', flush=True)
            record['final_status'] = bench.status()
            record['result'] = 'PASS'
    except Exception as error:
        record['result'] = 'FAIL'; record['error'] = str(error)
        raise
    finally:
        record['finished_utc'] = datetime.now(timezone.utc).isoformat()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(record, indent=2) + '\n')


if __name__ == '__main__': main()
