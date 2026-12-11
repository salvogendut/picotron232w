#!/usr/bin/env python3
"""Run PICOTERM from the shipped DSK under real CPC ROMs in the 1984 emulator.

The board is the production register and PerryNet code with a scripted
network/serial peer (rom_bridge.c). Screens are decoded from video RAM with
the CRTC start address applied, so hardware scrolling is checked as the
monitor would show it.

    python3 tests/test_rom.py /path/to/1984            # functional cases
    python3 tests/test_rom.py /path/to/1984 --bench    # throughput per profile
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

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
DSK = ROOT / 'dist' / 'PICOTERM.DSK'
# Firmware colour number (INK, BORDER) -> gate array hardware colour
HW = [20, 4, 21, 28, 24, 29, 12, 5, 13, 22, 6, 23, 30, 0, 31, 14, 7, 15, 18, 2, 19, 26, 25, 27, 10, 3, 11]


def dsk_file(image, name):
    """Contents of a file on a DATA-format DSK written by this build or AMSDOS."""
    raw = image.read_bytes()
    data = b''.join(raw[256 + t * 4864 + 256:256 + (t + 1) * 4864] for t in range(40))
    stem, ext = name.split('.')
    want = (stem.ljust(8) + ext.ljust(3)).encode()
    extents = []
    for e in range(64):
        entry = data[e * 32:(e + 1) * 32]
        if entry[0] == 0 and bytes(b & 0x7F for b in entry[1:12]) == want:
            extents.append(entry)
    assert extents, f'{name} not on {image}'
    blob = b''
    for entry in sorted(extents, key=lambda x: x[12] + 32 * x[14]):
        blocks = [b for b in entry[16:32] if b]
        blob += b''.join(data[b * 1024:(b + 1) * 1024] for b in blocks)[:entry[15] * 128]
    return blob


def build(emulator, binary):
    make = (emulator / 'Makefile').read_text().replace('\\\n', ' ')
    objects = re.search(r'^am_1984_OBJECTS = (.*)$', make, re.M)[1].replace('$(OBJEXT)', 'o').split()
    objects = [str(emulator / p) for p in objects if '1984-usifac.' not in p]
    fw = REPO / 'firmware/pico-w/src'
    # rom_bridge.c only needs the CPC struct layout; SDL types appear in it as
    # pointers, so the web build's SDL3 compat headers are enough to compile.
    subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-I' + str(emulator / 'src'), '-I' + str(fw),
                    '-I' + str(emulator / 'web/compat'),
                    str(ROOT / 'tests/rom_bridge.c'), str(fw / 'protocol.c'), str(fw / 'perrynet.c'),
                    *objects, '-Wl,--wrap=kbd_read_row', '-l:libSDL3.so.0', '-lcairo', '-lm',
                    '-o', str(binary)], check=True)


class Machine:
    """One emulator run with helpers for the screen, keys and network."""

    def __init__(self, emulator, binary, folder, model, scenario, dsk=DSK):
        self.folder = folder
        folder.mkdir()
        self.disk = folder / 'disk.dsk'        # the CPC writes to its disk
        shutil.copyfile(dsk, self.disk)
        rom = emulator / 'roms'
        basic = {464: 'BASIC_1.0.ROM', 664: 'BASIC_664.ROM', 6128: 'BASIC_1.1.ROM'}[model]
        amsdos = 'AMSDOS_664.ROM' if model == 664 else 'AMSDOS.ROM'
        config = folder / 'config'
        config.write_text(f'[machine]\nmodel={model}\n[hardware]\nusifac=true\nm4=false\nnet4cpc=false\n'
                          f'perryfi=false\nroms_board=false\n[display]\nscale=1\nfullscreen=false\n'
                          f'[roms]\nbasic={rom / basic}\nos={rom / f"OS_{model}.ROM"}\namsdos={rom / amsdos}\n')
        self.feed_path, self.sent_path = folder / 'feed.bin', folder / 'sent.bin'
        self.screen_path, self.cmd_path = folder / 'screen.txt', folder / 'cmds.txt'
        for p in (self.feed_path, self.sent_path, self.cmd_path):
            p.write_bytes(b'')
        self.log = (folder / 'log.txt').open('w+')
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', XDG_CONFIG_HOME=str(folder),
                   PT_SCENARIO=scenario, PT_FEED=str(self.feed_path), PT_SENT=str(self.sent_path),
                   PT_SCREEN=str(self.screen_path), PT_CMDS=str(self.cmd_path))
        self.proc = subprocess.Popen([str(binary), '--config=' + str(config), '--dd1',
                                      '--rom-os=' + str(rom / f'OS_{model}.ROM'), '--rom-slot=0:' + str(rom / basic),
                                      '--rom-slot=7:' + str(rom / amsdos), '--disk-a=' + str(self.disk), '--kbd-pty',
                                      '--exit-after=60000'], stdout=self.log, stderr=self.log, env=env)
        self.fd = None
        self.transcript = bytearray()
        self.cursor = 0
        until = time.monotonic() + 10
        while time.monotonic() < until and self.fd is None:
            self.log.seek(0)
            m = re.search(r'kbd PTY: (/dev/pts/\d+)', self.log.read())
            if m:
                self.fd = os.open(m[1], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            elif self.proc.poll() is not None:
                break
            else:
                time.sleep(.02)
        assert self.fd is not None, 'no keyboard PTY'

    def close(self):
        if self.log.closed:
            return
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self.proc.terminate()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()

    # Firmware text output (BASIC) streamed on the PTY.
    def wait_basic(self, text, seconds=40):
        pattern = b''.join(re.escape(bytes([b])) + b'+' for b in text.encode())
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            m = re.search(pattern, bytes(self.transcript[self.cursor:]))
            if m:
                self.cursor += m.end()
                return
            if select.select([self.fd], [], [], .05)[0]:
                try:
                    self.transcript.extend(os.read(self.fd, 65536))
                except BlockingIOError:
                    pass
            if self.proc.poll() is not None:
                break
        raise AssertionError(f'BASIC never printed {text!r}')

    def type(self, text):
        os.write(self.fd, text.encode('ascii'))

    def key(self, *names):
        with self.cmd_path.open('a') as f:
            for n in names:
                f.write(f'key {n}\n')

    def command(self, line):
        with self.cmd_path.open('a') as f:
            f.write(line + '\n')

    def feed(self, data):
        with self.feed_path.open('ab') as f:
            f.write(data)

    def sent(self):
        return self.sent_path.read_bytes()

    def screen(self):
        """(rows, attrs): 25 strings each; text decoded as CP437."""
        try:
            raw = self.screen_path.read_bytes()
        except FileNotFoundError:
            return [''] * 25, [''] * 25
        lines = raw.split(b'\n')[1:]
        rows = [line.decode('cp437') for line in lines[:25]]
        attrs = [line.decode('ascii') for line in lines[25:50]]
        return rows, attrs

    def text(self):
        return '\n'.join(self.screen()[0])

    def inks(self):
        """Hardware colours of ink 0 (background), ink 1 (text) and the border."""
        try:
            head = self.screen_path.read_bytes().split(b'\n', 1)[0].decode()
        except FileNotFoundError:
            return None
        return tuple(map(int, head.split()[3:6]))

    def wait_inks(self, pen, paper, border, seconds=10):
        want = (HW[paper], HW[pen], HW[border])
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if self.inks() == want:
                return
            time.sleep(.05)
        raise AssertionError(f'inks {self.inks()} != {want} (pen {pen}, paper {paper}, border {border})')

    def wait_screen(self, needle, seconds=30):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if (needle.search(self.text()) if isinstance(needle, re.Pattern) else needle in self.text()):
                return
            if self.proc.poll() is not None:
                break
            time.sleep(.05)
        raise AssertionError(f'screen never showed {needle!r}:\n{self.text()}')

    def wait_log(self, text, seconds=20):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.log.seek(0)
            if text in self.log.read():
                return
            if self.proc.poll() is not None:
                break
            time.sleep(.05)
        raise AssertionError('missing backend event: ' + text)

    def wait_sent(self, data, seconds=20):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if data in self.sent():
                return
            time.sleep(.05)
        raise AssertionError(f'CPC never sent {data!r}; sent {self.sent()!r}')

    def logtext(self):
        if self.log.closed:
            return (self.folder / 'log.txt').read_text()
        self.log.seek(0)
        return self.log.read()

    def start(self):
        self.wait_basic('Ready')
        self.type('RUN"PICOTERM\n')
        self.wait_screen('PICOTERM 1.0', 40)
        self.wait_screen('Q  Quit to BASIC', 40)

    def options(self):
        self.type('o')
        self.wait_screen('W  Save settings to PICOTERM.CFG')

    def back(self):
        self.key('ESC')
        self.wait_screen('Q  Quit to BASIC')

    def use_rs232(self, speed_steps=0, flow=False):
        """Configuration: link RS232, speed index 2 (9600) + steps, flow control."""
        self.options()
        self.type('m')
        self.wait_screen(re.compile(r'M  Connect via +RS232'))
        for _ in range(speed_steps):
            self.type('b')
            time.sleep(.15)
        if flow:
            self.type('y')
            self.wait_screen(re.compile(r'Y  Flow control +XON/XOFF'))
        self.back()
        self.wait_screen('C  Open the RS232 terminal')

    def connect(self, host):
        self.wait_screen(re.compile(r'Bus +\w+ \((auto|fixed)\)'))
        self.type('c')
        self.wait_screen('Host or IP[:port]:')
        self.type(host + '\n')

    def quit(self):
        self.type('q')
        self.wait_basic('Ready')


IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240


def check_row(m, row, expected, attrs=None):
    rows, attr = m.screen()
    assert rows[row].startswith(expected), f'row {row}: {rows[row]!r} != {expected!r}\n' + m.text()
    if attrs:
        assert attr[row].startswith(attrs), f'row {row} attrs: {attr[row]!r} != {attrs!r}'


# ---------------------------------------------------------------- scenarios
def menu(m, model):
    m.start()
    m.wait_screen('Wi-Fi    connected  IP 192.0.2.20  signal -55 dBm')
    m.wait_screen('PerryNet 1.0  PerryNet Pico W')
    m.wait_screen('fast (auto)')         # auto never picks turbo
    rows, attrs = m.screen()
    assert rows[0].startswith(' PICOTERM 1.0') and attrs[0].startswith('r' * 80), rows[0]
    m.wait_inks(26, 0, 0)                   # stock: bright white on black
    m.options()
    m.wait_screen(re.compile(r'I  Theme +white'))
    m.type('e')
    m.wait_screen(re.compile(r'E  Emulation +ASCII'))
    m.type('E')                             # SHIFT steps back
    m.wait_screen(re.compile(r'E  Emulation +ANSI'))
    m.wait_screen(re.compile(r'M  Connect via +Wi-Fi'))
    m.wait_screen(re.compile(r'X  Telnet protocol +on'))
    m.wait_screen(re.compile(r'A  Host / IP +\(none: A sets the host C connects to\)'))
    m.wait_screen(re.compile(r'Board Wi-Fi +connected  IP 192\.0\.2\.20  signal -55 dBm'))
    assert 'Speed (baud)' not in m.text()
    m.type('b')                             # RS232 settings hidden: no effect
    m.type('m')
    m.wait_screen(re.compile(r'M  Connect via +RS232'))
    m.wait_screen(re.compile(r'B  Speed \(baud\) +9600'))
    m.wait_screen(re.compile(r'Format +8N1, no RTS/CTS \(fixed by the board\)'))
    assert 'Telnet protocol' not in m.text()
    m.type('B')
    m.wait_screen(re.compile(r'B  Speed \(baud\) +2400'))
    m.type('y')
    m.wait_screen(re.compile(r'Y  Flow control +XON/XOFF'))
    m.type('x')                             # Telnet hidden: no effect
    m.back()
    m.wait_screen('C  Open the RS232 terminal')
    m.wait_screen('RS232 line: 2400 baud, 8N1, XON/XOFF flow control')
    m.options()
    m.type('M')
    m.wait_screen(re.compile(r'X  Telnet protocol +on'))
    m.back()
    m.wait_screen('C  Connect to a host')
    m.quit()
    log = m.logtext()
    assert 'PT_TEST CONTROL 33' in log and log.rstrip().count('PT_TEST CONTROL 32') >= 1, log


def telnet(m, model):
    m.start()
    negotiation = bytes([IAC, DO, 24, IAC, DO, 31, IAC, WILL, 1, IAC, WILL, 3, IAC, DO, 1,
                         IAC, SB, 24, 1, IAC, SE])
    m.feed(negotiation + b'\x1b[2J\x1b[HWelcome to the \x1b[7mtest\x1b[0m BBS\r\n'
           b'Literal \xff\xff byte\r\n')
    m.connect('bbs.example:2323')
    m.wait_log('PT_TEST OPEN bbs.example 2323 flags 3')
    m.wait_log('PT_TEST RECV_MAX 511')
    m.wait_screen('Welcome to the test BBS')
    check_row(m, 0, 'Welcome to the test BBS', 'nnnnnnnnnnnnnnnrrrrnnnn')
    check_row(m, 1, 'Literal   byte')      # IAC IAC -> CP437 255, a blank glyph
    m.wait_sent(bytes([IAC, WILL, 24]))
    s = m.sent()
    for want in [bytes([IAC, WILL, 31, IAC, SB, 31, 0, 80, 0, 25, IAC, SE]), bytes([IAC, DO, 1]),
                 bytes([IAC, DO, 3]), bytes([IAC, WONT, 1]), bytes([IAC, SB, 24, 0]) + b'ANSI' + bytes([IAC, SE])]:
        assert want in s, f'missing {want!r} in {s!r}'
    before = len(m.sent())
    m.type('hi\n')
    m.wait_sent(b'hi\r\n')
    assert 'hi' not in m.screen()[0][2], 'server echoes: no local echo expected'
    m.key('UP', 'SHIFT+UP', 'CLR', 'ESC')
    m.wait_sent(b'\x1b[A\x1b[5~\x1b[3~\x1b')
    assert m.sent()[before:].count(b'\x1b') == 4
    m.key('COPY')
    m.wait_screen('D hang up')
    m.key('ESC')
    until = time.monotonic() + 10
    while 'D hang up' in m.text() and time.monotonic() < until:
        time.sleep(.05)
    assert 'D hang up' not in m.text()
    m.feed(b'second line\r\n')
    m.wait_screen('second line')
    m.command('close')
    m.wait_screen('Connection closed - press a key')
    m.type(' ')
    m.wait_screen('Q  Quit to BASIC')
    m.quit()


def ansi(m, model):
    """Screen operations, checked cell by cell."""
    m.start()
    m.connect('ansi.example')
    m.wait_log('PT_TEST OPEN ansi.example 23 flags 3')
    m.feed(b'\x1b[2J\x1b[H' + b''.join(b'line %02d\r\n' % i for i in range(1, 31)) + b'line 31')
    m.wait_screen('line 31')
    check_row(m, 0, 'line 07')
    check_row(m, 24, 'line 31')
    # Scroll region with a fixed status row: hardware scroll + copy-back.
    m.feed(b'\x1b[1;24r\x1b[25;1H\x1b[7m STATUS \x1b[0m\x1b[24;1Hlast\r\nscroll A\r\nscroll B')
    m.wait_screen('scroll B')
    check_row(m, 24, ' STATUS ', 'rrrrrrrr')
    check_row(m, 23, 'scroll B')
    check_row(m, 22, 'scroll A')
    check_row(m, 21, 'last')
    check_row(m, 0, 'line 09')
    # Small region at the top: software scroll.
    m.feed(b'\x1b[2;4r\x1b[4;1Hr4\r\nr5\x1b[r')
    m.wait_screen('r5')
    check_row(m, 2, 'r4')
    check_row(m, 3, 'r5')
    check_row(m, 4, 'line 13')
    # Reverse index at the top scrolls down; the screen is cleared after.
    m.feed(b'\x1b[H\x1bMtop\x1b[2J\x1b[H')
    m.wait_screen(re.compile(r'^\s*$', re.S), 10)
    m.feed(b'\x1b[1;1HABCDEFGH\x1b[1;3H\x1b[2@'
           b'\x1b[2;1HABCDEFGH\x1b[2;1H\x1b[3P'
           b'\x1b[3;1H\x1b(0lqqk\x1b(B\xc9\xcd\xbb'
           b'\x1b[4;1H' + b'x' * 85 +
           b'\x1b[6;1Ha\tb'
           b'\x1b[7;1Hhello world\x1b[7;6H\x1b[K'
           b'\x1b[8;1Habcdef\x1b[8;2H\x1b[2X'
           b'\x1b[9;1H\x1b[7mINV\x1b[0m \x1b[47;30mBG\x1b[0m \x1b[4mUL\x1b[0m'
           b'\x1b[10;1Hrow10\x1b[11;1Hrow11\x1b[10;1H\x1b[L'
           b'\x1b[13;1Hdel me\x1b[14;1Hkeep\x1b[13;1H\x1b[M'
           b'\x1b[15;1H\x1b[?7l' + b'y' * 84 + b'Y\x1b[?7h'
           b'\x1b[20;5H\x1b[6n'
           b'\x1b[21;1Hsave\x1b7\x1b[1;70H\x1b8!'
           b'\x1b[22;1H\x1b[5Cright\x1b[3Dx\x1b[1A^'
           b'\x1b[24;80HZ\x1b[25;1Hdone')
    m.wait_screen('done')
    check_row(m, 0, 'AB  CDEFGH')
    check_row(m, 1, 'DEFGH   ')
    check_row(m, 2, '┌──┐╔═╗')
    check_row(m, 3, 'x' * 80)
    check_row(m, 4, 'xxxxx ')
    check_row(m, 5, 'a       b')
    check_row(m, 6, 'hello ')
    check_row(m, 7, 'a  def')
    check_row(m, 8, 'INV BG UL', 'rrrnrrnuu')
    check_row(m, 9, ' ' * 80)
    check_row(m, 10, 'row10')
    check_row(m, 11, 'row11')
    check_row(m, 12, 'keep')
    check_row(m, 14, 'y' * 79 + 'Y')                # DECAWM off: no wrap
    check_row(m, 15, ' ' * 80)
    m.wait_sent(b'\x1b[20;5R')
    check_row(m, 20, 'save!   ^')            # ESC 8 restores; CUU from row 22 col 8
    check_row(m, 21, '     rixht')
    assert m.screen()[0][23][79] == 'Z'
    check_row(m, 24, 'done')
    m.command('close')
    m.wait_screen('Connection closed')
    m.type(' ')
    m.wait_screen('Q  Quit to BASIC')
    m.quit()


def config(m, model):
    """Colours, the text/background guard, and settings saved by the loader."""
    m.start()
    m.connect('saved.example:2323')         # this scenario refuses it
    m.wait_screen('Connection failed: could not connect')
    m.type(' ')
    m.wait_screen('Last host: saved.example:2323')
    m.options()
    m.wait_screen(re.compile(r'A  Host / IP +saved\.example:2323'))
    m.type('a')                             # edit the host on this page
    m.wait_screen('Return keeps, ESC cancels.')
    m.key(*['DEL'] * 4)                     # matrix keys and PTY text are
    m.wait_screen(re.compile(r'A  Host / IP +saved\.example: *\n'))   # separate
    m.type('8023\n')
    m.wait_screen(re.compile(r'A  Host / IP +saved\.example:8023'))
    m.type('a')
    m.wait_screen('Return keeps, ESC cancels.')
    m.type('zzz')
    m.wait_screen('saved.example:8023zzz')
    m.key('ESC')                            # cancel puts the old text back
    m.wait_screen(re.compile(r'A  Host / IP +saved\.example:8023 *\n'))
    m.type('G')                             # background back from 0: 26 is
    m.wait_screen(re.compile(r'G  Background +25 pastel yellow'))   # the text
    m.wait_screen(re.compile(r'I  Theme +custom'))
    m.wait_inks(26, 25, 0)
    m.type('g')
    m.wait_screen(re.compile(r'G  Background +0 black'))
    m.type('i')                             # custom -> first preset
    m.wait_screen(re.compile(r'I  Theme +white'))
    m.type('i')
    m.wait_screen(re.compile(r'I  Theme +green'))
    m.wait_screen(re.compile(r'F  Text +18 bright green'))
    m.wait_inks(18, 0, 0)
    m.type('h')
    m.wait_screen(re.compile(r'H  Border +1 blue'))
    m.wait_inks(18, 0, 1)
    m.type('x')
    m.wait_screen(re.compile(r'X  Telnet protocol +off'))
    m.type('w')
    m.wait_screen('Settings saved to PICOTERM.CFG.', 60)
    m.wait_screen(re.compile(r'I  Theme +custom'))
    m.wait_inks(18, 0, 1)
    m.back()
    m.quit()
    m.type('RUN"PICOTERM\n')               # a fresh load reads the file
    m.wait_screen('Last host: saved.example:8023', 60)
    m.wait_inks(18, 0, 1)
    m.options()
    m.wait_screen(re.compile(r'I  Theme +custom'))
    m.wait_screen(re.compile(r'H  Border +1 blue'))
    m.wait_screen(re.compile(r'X  Telnet protocol +off'))
    m.back()
    m.quit()
    log = m.logtext()
    assert log.count('PT_TEST CONTROL 33') == 2, 'the save must not restart the board session\n' + log
    m.close()
    saved = dsk_file(m.disk, 'PICOTERM.CFG')
    text = saved.split(b'\x1a', 1)[0]
    assert text == (b'EMUL=0\r\nECHO=0\r\nRETURN=0\r\nDEL=0\r\nBAUD=2\r\nTHEME=5\r\nPACING=0\r\n'
                    b'TELNET=0\r\nPEN=18\r\nPAPER=0\r\nBORDER=1\r\nLINK=0\r\nFLOW=0\r\n'
                    b'HOST=saved.example:8023\r\n'), saved


def connect_fail(m, model):
    m.start()
    m.connect('nowhere.example:80')
    m.wait_screen('Connection failed: could not connect')
    m.type(' ')
    m.wait_screen('Q  Quit to BASIC')
    m.quit()


def rejoin(m, model):
    m.start()
    m.wait_screen('Wi-Fi    radio off')
    m.type('r')
    m.wait_log('PT_TEST WIFI_JOIN')
    m.wait_screen('Wi-Fi    connected  IP 192.0.2.20  signal -55 dBm', 30)
    m.wait_screen('Bus      fast (auto)')       # the safe pace was only for the join
    log = m.logtext()
    assert log.count('PT_TEST WIFI_STATUS joining') >= 2, 'the join must be watched\n' + log
    assert 'PT_TEST CORE0_STALL' in log, log            # a 2.5 s silence is waited out
    m.type('r')                         # a working link is left alone
    m.wait_screen('Wi-Fi is already connected: no join is needed.')
    m.type(' ')
    m.quit()
    log = m.logtext()
    assert log.count('PT_TEST WIFI_JOIN') == 1, log


def rejoin_fail(m, model):
    m.start()
    m.wait_screen('Wi-Fi    radio off')
    m.type('r')
    m.wait_screen('Join failed: the saved network was not found.', 30)
    m.type(' ')
    m.wait_screen('Wi-Fi    network not found')
    m.quit()


def absent(m, model):
    m.start()
    m.wait_screen('no reply: check the card', 30)
    m.type('c')
    m.wait_screen('The board is not answering')
    m.type(' ')
    m.quit()


def serial(m, model):
    m.start()
    m.use_rs232()
    m.type('c')
    m.wait_log('PT_TEST UART_BAUD 9600')
    m.feed(b'\x1b[2J\x1b[HRS232 hello\r\n')
    m.wait_screen('RS232 hello')
    m.type('abc\n')
    m.wait_sent(b'abc\r')
    assert b'abc\r\n' not in m.sent()
    m.key('COPY')
    m.wait_screen('D leave')
    m.type('d')
    m.wait_screen('Q  Quit to BASIC')
    m.wait_log('PT_TEST CONTROL 33')
    m.quit()
    log = m.logtext()
    assert 'PT_TEST CONTROL 32' in log and 'PT_TEST CONTROL 12' in log, log


def serial_mute(m, model):
    m.start()
    m.use_rs232()
    m.type('c')
    m.wait_screen('did not confirm the RS232 speed', 20)
    m.type(' ')
    m.wait_screen('Q  Quit to BASIC')
    m.quit()


def serial_flow(m, model):
    """115200 baud is faster than the CPC can draw: XON/XOFF must lose nothing."""
    m.start()
    m.use_rs232(speed_steps=4, flow=True)
    m.wait_screen('RS232 line: 115200 baud, 8N1, XON/XOFF flow control')
    m.type('c')
    m.wait_log('PT_TEST UART_BAUD 115200')
    m.feed(LINES)
    m.wait_log('PT_TEST UART_IDLE', 120)
    m.wait_screen('L00399 ')
    rows = m.screen()[0]
    for i, row in enumerate(rows[21:24]):
        assert row.startswith('L%05d The quick brown fox jumps over the lazy dog. 0123456789 ABCDEFGHIJKLMNOP'
                              % (397 + i)), rows
    log = m.logtext()
    assert 'PT_TEST UART_XOFF' in log and 'PT_TEST UART_XON' in log and 'UART_OVERRUN' not in log, log[-3000:]
    # The far end's XOFF holds our typing until its XON.
    m.feed(b'\x13')
    time.sleep(1)
    m.type('z')
    time.sleep(1.5)
    assert b'z' not in m.sent(), 'typing went out during XOFF'
    m.feed(b'\x11')
    m.wait_sent(b'z')
    m.key('COPY')
    m.wait_screen('D leave')
    m.type('d')
    m.wait_screen('Q  Quit to BASIC')
    m.quit()


LINES = b''.join(b'L%05d The quick brown fox jumps over the lazy dog. 0123456789 ABCDEFGHIJKLMNOP\r\n' % i
                 for i in range(400))

CASES = {'menu': menu, 'telnet': telnet, 'ansi': ansi, 'config': config, 'connect-fail': connect_fail,
         'rejoin': rejoin, 'rejoin-fail': rejoin_fail, 'absent': absent, 'serial': serial,
         'serial-mute': serial_mute, 'serial-flow': serial_flow}


SCENARIO = {'config': 'connect-fail', 'rejoin': 'offline-stall', 'rejoin-fail': 'offline-nonet'}


def run_case(emulator, binary, folder, model, name):
    m = Machine(emulator, binary, folder, model, SCENARIO.get(name, name))
    try:
        CASES[name](m, model)
        return {'model': model, 'case': name, 'result': 'PASS'}
    except Exception:
        (ROOT / 'review').mkdir(exist_ok=True)
        (ROOT / 'review' / f'failure-{model}-{name}.txt').write_text(
            m.text() + '\n\n' + m.logtext()[-20000:] + '\n\nSENT ' + repr(m.sent()[-2000:]))
        raise
    finally:
        m.close()


# ---------------------------------------------------------------- benchmark
PICO4EWEN = ROOT.parent / 'pico4ewenterm' / 'dist' / 'PICO4EWN.DSK'


def bench_tcp(emulator, binary, folder, presses, label):
    """PICOTERM, raw TCP (Telnet off): the CPC receive and draw path."""
    m = Machine(emulator, binary, folder, 6128, 'connected')
    try:
        m.start()
        m.wait_screen(re.compile(r'Bus +\w+ \(auto\)'))
        m.options()
        for _ in range(presses):
            m.type('p')
            time.sleep(.3)
        m.type('x')
        m.wait_screen(re.compile(r'X  Telnet protocol +off'))
        m.back()
        m.feed(LINES)
        m.connect('bench.example')
        m.command('close')
        m.wait_screen('Connection closed', 240)
        served, first, last = map(int, re.search(r'REMOTE_CLOSE served=(\d+) first=(\d+) last=(\d+)',
                                                 m.logtext()).groups())
        rows = m.screen()[0]
        assert rows[21].startswith('L00398 The quick brown fox') and rows[22].startswith('L00399 '), rows
        return {'client': 'PICOTERM 1.0', 'link': 'Wi-Fi TCP', 'profile': label, 'bytes': served,
                'emulated_ms': last - first, 'bytes_per_second': round(served * 1000 / (last - first))}
    finally:
        m.close()


def bench_pico4ewen(emulator, binary, folder, fast):
    """PICO4EWEN 1.0.0 from its shipped DSK, same board stub and payload."""
    m = Machine(emulator, binary, folder, 6128, 'connected', dsk=PICO4EWEN)
    try:
        m.wait_basic('Ready')
        m.type('RUN"PICO4EWN\n')
        m.wait_basic('Q Quit', 60)
        if fast:
            m.type('f')
            m.wait_basic('Bus speed: Fast')
            m.wait_basic('Q Quit')
        m.feed(LINES)
        m.type('c')
        m.wait_basic('blank cancels): ')
        m.type('bench.example\n')
        m.command('close')
        m.wait_basic('Disconnected.', 400)
        served, first, last = map(int, re.search(r'REMOTE_CLOSE served=(\d+) first=(\d+) last=(\d+)',
                                                 m.logtext()).groups())
        return {'client': 'PICO4EWEN 1.0.0', 'link': 'Wi-Fi TCP', 'profile': 'Fast' if fast else 'Safe',
                'bytes': served, 'emulated_ms': last - first,
                'bytes_per_second': round(served * 1000 / (last - first))}
    finally:
        m.close()


def bench_serial(emulator, binary, folder, flow):
    """PICOTERM at 115200 baud, faster than it can draw: with and without XON/XOFF."""
    m = Machine(emulator, binary, folder, 6128, 'flow' if flow else 'connected')
    try:
        m.start()
        m.use_rs232(speed_steps=4, flow=flow)
        m.type('c')
        m.wait_log('PT_TEST UART_BAUD 115200')
        m.feed(LINES)
        m.wait_log('PT_TEST UART_IDLE', 240)
        served, first, now, lost = map(int, re.search(
            r'UART_IDLE served=(\d+) first=(\d+) now=(\d+) overruns=(\d+)', m.logtext()).groups())
        if flow:
            m.wait_screen('L00399 ')
        return {'client': 'PICOTERM 1.0', 'link': 'RS232 115200 baud', 'profile': 'auto (fast)',
                'flow_control': 'XON/XOFF' if flow else 'none', 'bytes': served, 'bytes_dropped': lost,
                'emulated_ms': now - first, 'bytes_per_second': round((served - lost) * 1000 / (now - first))}
    finally:
        m.close()


def bench(emulator, binary, root):
    results = []
    for i, (presses, label) in enumerate(((3, 'turbo'), (2, 'fast'), (1, 'safe'))):
        results.append(bench_tcp(emulator, binary, root / f't{i}', presses, label))
        print(results[-1], flush=True)
    for fast in (False, True):
        results.append(bench_pico4ewen(emulator, binary, root / f'p{int(fast)}', fast))
        print(results[-1], flush=True)
    for flow in (True, False):
        results.append(bench_serial(emulator, binary, root / f's{int(flow)}', flow))
        print(results[-1], flush=True)
    return {'payload': '400 lines of 80 characters + CR LF (32400 bytes), scrolling the whole screen',
            'disk_sha256': hashlib.sha256(DSK.read_bytes()).hexdigest(),
            'results': results,
            'scope': 'CPC 6128 ROMs in the 1984 emulator with its memory contention and interrupts, the '
                     'production PerryNet framing code and a scripted peer. TCP: emulated time from the first '
                     'to the last TCP_RECV that returned data. RS232: from the first byte on the line until '
                     'the CPC has taken every byte from the board. The emulated board never misses a bus '
                     'cycle, so the fast and turbo figures are upper bounds until measured on hardware.'}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('emulator', type=Path)
    p.add_argument('--bench', action='store_true')
    p.add_argument('--only', help='comma-separated case names')
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix='picoterm-rom-') as td:
        folder = Path(td)
        binary = folder / '1984-test'
        build(args.emulator, binary)
        if args.bench:
            report = bench(args.emulator, binary, folder)
            (ROOT / 'review/performance.json').write_text(json.dumps(report, indent=2) + '\n')
            return
        cases = [(model, 'menu') for model in (464, 664, 6128)]
        cases += [(6128, 'telnet'), (464, 'telnet'), (6128, 'ansi'), (664, 'ansi'), (6128, 'connect-fail'),
                  (6128, 'rejoin'), (464, 'rejoin-fail'), (6128, 'absent'), (464, 'serial'), (6128, 'serial'), (6128, 'serial-mute'),
                  (6128, 'config'), (464, 'config'), (6128, 'serial-flow')]
        if args.only:
            wanted = set(args.only.split(','))
            cases = [c for c in cases if c[1] in wanted]
            assert cases, 'no such case'

        def one(item):
            i, (model, name) = item
            result = run_case(args.emulator, binary, folder / str(i), model, name)
            print(result, flush=True)
            return result
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(one, enumerate(cases)))
    if args.only:                       # the record is for the full suite
        return
    (ROOT / 'review/rom-tests.json').write_text(json.dumps({
        'scope': 'CPC ROMs and the shipped DSK; production register and PerryNet framing code with a '
                 'scripted network and serial peer; no PIO timing, RF or electrical validation',
        'disk_sha256': hashlib.sha256(DSK.read_bytes()).hexdigest(), 'cases': results}, indent=2) + '\n')


if __name__ == '__main__':
    main()
