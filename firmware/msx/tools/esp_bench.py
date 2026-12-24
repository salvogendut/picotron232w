#!/usr/bin/env python3
"""Exercise the MSX firmware's ESP UNAPI protocol over USB, without an MSX.

The console's "bridge" command makes the Pico's USB port speak the same byte
protocol the ESP UNAPI BIOS uses on ports 06h/07h. This tool switches to bridge
mode and runs the BIOS start-up sequence, then a DNS lookup and a TCP exchange.
Works on a bare Pico W / Pico 2 W. Reboot the Pico (or replug it) afterwards.

  esp_bench.py [--port /dev/ttyACM0] [--host example.com] [--tcp-port 80]
"""
import argparse
import sys
import time

import serial  # pyserial


class Esp:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=0.1)

    def read_until(self, token, seconds):
        buf, end = b'', time.time() + seconds
        while time.time() < end:
            buf += self.s.read(256)
            if token in buf:
                return buf
        raise SystemExit(f'timeout waiting for {token!r}, got {buf[-80:]!r}')

    def read_exact(self, n, seconds=12):
        buf, end = b'', time.time() + seconds
        while len(buf) < n and time.time() < end:
            buf += self.s.read(n - len(buf))
        if len(buf) < n:
            raise SystemExit(f'short reply: {buf!r}')
        return buf

    def command(self, cmd, data=b'', seconds=12):
        self.s.write(bytes([cmd, len(data) >> 8, len(data) & 255]) + data)
        head = self.read_exact(4, seconds)
        if head[0] != cmd:
            raise SystemExit(f'reply for {head[0]} to command {cmd}')
        size = head[2] << 8 | head[3]
        return head[1], self.read_exact(size, seconds) if size else b''

    def quick(self, cmd, seconds=12):
        self.s.write(bytes([cmd]))
        return self.read_exact(2, seconds)


def ip(b):
    return '.'.join(str(x) for x in b)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--port', default='/dev/ttyACM0')
    p.add_argument('--host', default='example.com')
    p.add_argument('--tcp-port', type=int, default=80)
    a = p.parse_args()
    e = Esp(a.port)
    e.s.write(b'\rbridge\r')
    e.read_until(b'BRIDGE', 3)
    time.sleep(0.3)
    e.s.reset_input_buffer()

    # As ESPUNAPI.asm does at boot: '?' -> "OK", 'W' -> "Ready", 'V', capabilities.
    e.s.write(b'?'); e.read_until(b'OK', 2); print('? -> OK')
    e.s.write(b'W'); e.read_until(b'Ready', 3); print('W -> Ready')
    e.s.write(b'V'); v = e.read_exact(3); print(f'V -> firmware {v[1]}.{v[2]}')
    e.s.write(b'g'); head = e.read_exact(4); body = e.read_exact(head[2] << 8 | head[3])
    ssid = body[1:].split(b'\0')[0].decode(errors='replace')
    print(f'g -> station status {body[0]}, SSID {ssid!r}')
    rc, d = e.command(1, b'\x01'); print(f'GET_CAPAB 1 -> rc {rc}, {d.hex()}')
    rc, d = e.command(2, b'\x01'); print(f'GET_IPINFO local -> rc {rc}, {ip(d)}')
    rc, d = e.command(6, a.host.encode() + b'\0'); print(f'DNS {a.host} -> rc {rc}, {ip(d) if not rc else "-"}')
    if rc:
        sys.exit(1)
    target = d
    port = a.tcp_port
    rc, d = e.command(13, target + bytes([port & 255, port >> 8, 0xff, 0xff, 0, 0, 0]))
    print(f'TCP_OPEN {ip(target)}:{port} -> rc {rc}')
    if rc:
        sys.exit(1)
    conn = d[0]
    request = f'HEAD / HTTP/1.0\r\nHost: {a.host}\r\n\r\n'.encode()
    rc, _ = e.command(17, bytes([conn, 0]) + request); print(f'TCP_SEND -> rc {rc}')
    got, end = b'', time.time() + 10
    while time.time() < end:
        rc, d = e.command(18, bytes([conn, 0, 8]))
        if d:
            got += d[2:]
        rc, st = e.command(16, bytes([conn]))
        if rc or (st[1] != 4 and not (st[2] | st[3])):
            break
        if not d:
            time.sleep(0.05)
    first = got.split(b'\r\n')[0].decode(errors='replace')
    print(f'TCP_RCV -> {len(got)} bytes; first line {first!r}')
    rc, _ = e.command(14, bytes([conn])); print(f'TCP_CLOSE -> rc {rc}')
    print('Bridge test passed. Reboot the Pico to leave bridge mode.')


if __name__ == '__main__':
    main()
