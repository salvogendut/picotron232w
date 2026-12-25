#!/usr/bin/env python3
"""PICOTERM-128 tests in the 1986 C128 emulator, with its PICOTRON/232/W card.

    python3 tests/test_1986.py EMU1986 CPM_DISK [--rom DIR] [--wrap CMD] [--json PATH]

EMU1986 is a 1986 binary with the PICOTRON/232/W card. CPM_DISK is a C128
CP/M 3 system disk image (D64 or D71); it is copied, never changed. --rom
names 1986's ROM folder (default: roms/ next to EMU1986). --wrap runs 1986
through a command, such as "distrobox enter BOX --" where its libraries live.

Each case boots CP/M from a copy of CPM_DISK with PICOTERM.D64 in drive B,
types a script through 1986's --paste (5 frames a key), runs a set number of
frames headless, and saves a snapshot. The screen is read back from the
snapshot's VDC RAM (tests/vsf1986.py). Scripted Telnet hosts and a serial
peer on the card's DB9 (--picotron-tcp) run on localhost. 1986's paste
types only printable ASCII and Return, so the session bar (F1, HELP, ESC)
is not covered here.
"""
from pathlib import Path
import argparse
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
import vsf1986          # noqa: E402
import build            # noqa: E402  (boot_sector, cpmdisk)

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
PASTE_AT = 1800                         # CP/M is at A> well before this
KEY_FRAMES = 5                          # 1986's paste: press, 2 frames, release, 1 frame
PAL_HZ = 985248 / (63 * 312)            # C128 PAL frame rate, 50.12 Hz
FLOOD_LINES = 3000
FLOOD_TEXT = b'The quick brown fox jumps over the lazy dog; PICOTERM-128 throughput.'
A_ALT, A_REV, A_UL, A_BLINK = 0x80, 0x40, 0x20, 0x10


def pad(n):
    """Spaces typed while waiting: ignored by the menus, stripped by the hosts."""
    return ' ' * n


START = 'B:PICOTERM\n' + pad(100)       # load from drive B and reach the menu


def flood_line(i):
    return b'%04d ' % i + FLOOD_TEXT + b'\r\n'


# ------------------------------------------------------------------ hosts
class Host(threading.Thread):
    """A localhost server; every byte received is logged per connection."""

    def __init__(self, handler):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.handler = handler
        self.conns = []

    def run(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            log = {'rx': bytearray(), 'lines': [], 'ttype': None, 'naws': None, 'cpr': None}
            self.conns.append(log)
            threading.Thread(target=self.handler, args=(c, log), daemon=True).start()

    def close(self):
        self.sock.close()


PAGE = (b'\x1b[2J\x1b[H'
        b'\x1b[1;37;44m PICOTERM-128 TEST \x1b[0m\r\n'
        b'\r\n'
        b'\xc9' + b'\xcd' * 24 + b'\xbb\r\n'
        b'\xba\x1b[31mred\x1b[0m \x1b[32mgreen\x1b[0m \x1b[4munder\x1b[0m \x1b[5mblink\x1b[0m\xba\r\n'
        b'\x1b[7mrev\x1b[0m \x1b[42mgbg\x1b[0m\r\n'
        b'\x1b(0lqk\x1b(B\r\n'
        b'\x1b[10;40Hat 10,40\x1b[6n'
        b'\x1b[20;1H> ')


def telnet_handler(c, log):
    """Negotiates like a BBS, then: page, flood, bye; other lines echo as GOT."""
    c.sendall(bytes([IAC, DO, 24, IAC, DO, 31, IAC, WILL, 1, IAC, WILL, 3,
                     IAC, SB, 24, 1, IAC, SE]))
    c.sendall(b'PICOTERM-128 test host\r\nType page, flood or bye.\r\n> ')
    line, tn, sb, esc = b'', 0, b'', b''
    while True:
        try:
            d = c.recv(4096)
        except OSError:
            return
        if not d:
            return
        log['rx'] += d
        for b in d:
            if tn == 1:
                tn = 3 if b == SB else 2 if b >= WILL else 0
                continue
            if tn == 2:
                tn = 0
                continue
            if tn in (3, 4):
                if tn == 4 and b == SE:
                    tn = 0
                    if sb[:2] == bytes([24, 0]):
                        log['ttype'] = sb[2:].decode('latin-1')
                    elif sb[:1] == bytes([31]) and len(sb) == 5:
                        log['naws'] = (sb[1] << 8 | sb[2], sb[3] << 8 | sb[4])
                    sb = b''
                elif tn == 4:
                    sb += bytes([b]) if b == IAC else b''
                    tn = 3
                elif b == IAC:
                    tn = 4
                else:
                    sb += bytes([b])
                continue
            if b == IAC:
                tn = 1
                continue
            if esc or b == 27:                  # a reply such as a CPR
                esc += bytes([b])
                if len(esc) > 2 and 64 <= b <= 126:
                    if esc.endswith(b'R'):
                        log['cpr'] = esc.decode('latin-1')
                    esc = b''
                continue
            if b == 13:
                word = line.strip().decode('latin-1')
                line = b''
                if not word:
                    continue
                log['lines'].append(word)
                if word == 'page':
                    c.sendall(PAGE)
                elif word == 'flood':
                    c.sendall(b''.join(flood_line(i) for i in range(1, FLOOD_LINES + 1)) + b'> ')
                elif word == 'bye':
                    c.sendall(b'\r\nGoodbye\r\n')
                    time.sleep(0.2)
                    c.close()
                    return
                else:
                    c.sendall(b'\r\nGOT ' + word.upper().encode() + b'\r\n> ')
            elif 32 <= b < 127:
                line += bytes([b])


class SerialPeer(threading.Thread):
    """The far end of the card's DB9: connects to 1986's --picotron-tcp port,
    answers the first byte with a banner, echoes lines, floods on 'flood'."""

    def __init__(self, port, lines):
        super().__init__(daemon=True)
        self.port, self.lines_out = port, lines
        self.rx, self.lines = bytearray(), []

    def run(self):
        for _ in range(1200):
            try:
                c = socket.create_connection(('127.0.0.1', self.port))
                break
            except OSError:
                time.sleep(0.05)
        else:
            return
        c.settimeout(600)
        greeted, line = False, b''
        while True:
            try:
                d = c.recv(4096)
            except OSError:
                return
            if not d:
                return
            self.rx += d
            if not greeted:
                c.sendall(b'\r\nSERIAL PEER READY\r\n$ ')
                greeted = True
            for b in d:
                if b == 13:
                    word = line.strip().decode('latin-1')
                    line = b''
                    if not word:
                        continue
                    self.lines.append(word)
                    if word == 'flood':
                        c.sendall(b''.join(flood_line(i) for i in range(1, self.lines_out + 1)) + b'$ ')
                    else:
                        c.sendall(b'\r\nSER ' + word.upper().encode() + b'\r\n$ ')
                elif 32 <= b < 127:
                    line += bytes([b])


# ------------------------------------------------------------------ runner
class Runner:
    def __init__(self, args):
        self.emu = str(Path(args.emu).resolve())
        self.rom = args.rom or str(Path(self.emu).parent / 'roms')
        self.cpm = Path(args.cpm).resolve()
        self.wrap = shlex.split(args.wrap) if args.wrap else []
        self.work = Path(tempfile.mkdtemp(prefix='picoterm128-'))
        self.com = (ROOT / 'dist' / 'PICOTERM.COM').read_bytes()

    def disk(self, name, cfg=None):
        """A PICOTERM.D64 for drive B, with an optional PICOTERM.CFG."""
        files = [('PICOTERM.COM', self.com)]
        if cfg is not None:
            text = ''.join(f'{k}={v}\r\n' for k, v in cfg.items()).encode() + b'\x1a'
            files.append(('PICOTERM.CFG', text))
        path = self.work / name
        path.write_bytes(build.cpmdisk.build(files, build.boot_sector()))
        return path

    def run(self, name, script, frames, disk, card=True, db9_port=None):
        """Boot, type script, run to frame `frames`, return the snapshot."""
        cpm = self.work / ('cpm-' + name + self.cpm.suffix)
        shutil.copyfile(self.cpm, cpm)
        conf = self.work / (name + '.conf')
        conf.write_text('\n'.join([
            f'rom_dir = {self.rom}', f'disk2 = {disk}', 'second_drive = 1',
            'drive_type = 1571', 'drive2_type = 1571', 'vdc_ram_kb = 64',
            'display_columns = 80', 'notify_mode = 0',
            f'picotron_enabled = {1 if card else 0}', 'picotron_page = de',
            'picotron_link = modem',
            f'picotron_rs232 = {"tcp" if db9_port else "none"}',
            f'picotron_rs232_port = {db9_port or 6551}', '']))
        vsf = self.work / (name + '.vsf')
        if vsf.exists():
            vsf.unlink()
        cmd = self.wrap + ['env', f'C128_CONFIG_PATH={conf}', 'SDL_VIDEO_DRIVER=dummy',
                           'SDL_AUDIO_DRIVER=dummy', self.emu, '--no-throttle',
                           '--disk', str(cpm), '--frames', str(frames),
                           '--paste-at', str(PASTE_AT), '--paste', script,
                           '--save-snapshot', str(vsf)]
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
        if not vsf.exists():
            raise RuntimeError(f'1986 saved no snapshot ({r.returncode}):\n'
                               + r.stdout.decode(errors='replace')[-2000:])
        return vsf1986.Snapshot(vsf)


def end_frame(script, tail):
    """The frame `tail` frames after the last key of script (and the Return
    1986 adds) has been typed."""
    return PASTE_AT + (len(script) + 2) * KEY_FRAMES + tail


def before_return(script):
    """A frame just before 1986 types the Return it adds after script."""
    return PASTE_AT + len(script) * KEY_FRAMES


def lines_of(snap):
    return vsf1986.screen_lines(snap)


def picoterm_rows(snap, com):
    """PICOTERM's own 24 terminal rows (its RAM copy, which the VDC follows a
    pass later), through its row pointer table at 7A00h. None when the
    snapshot caught the table in the middle of a scroll."""
    for base in (0x10000, 0):           # the TPA's bank holds PICOTERM at 0100h
        if snap.ram[base + 0x100:base + 0x200] == com[:0x100]:   # code, not variables
            break
    else:
        raise AssertionError('PICOTERM not found in the C128 RAM')
    ptr = snap.ram[base + 0x7A00:base + 0x7A00 + 25]
    if sorted(ptr) != list(range(0x61, 0x61 + 25)):
        return None
    return [''.join(chr(c) if 32 <= c < 127 else '#' if c >= 128 else '.'
                    for c in snap.ram[base + (p << 8):base + (p << 8) + 80])
            for p in ptr[:24]]


def flood_numbers(lines):
    """Flood line numbers in lines; None if one is damaged. The last one may
    be still arriving."""
    nums, want = [], FLOOD_TEXT.decode()
    found = [l for l in lines if len(l) > 5 and l[:4].isdigit() and l[4] == ' ']
    for k, l in enumerate(found):
        body = l[5:].rstrip()
        if body != want and not (k == len(found) - 1 and want.startswith(body)):
            return None
        nums.append(int(l[:4]))
    return nums


# ------------------------------------------------------------------ cases
def case_baseline(rn):
    """CP/M's own screen and font, for the restore check."""
    script = 'dir b:'
    snap = rn.run('baseline', script, end_frame(script, 400), rn.disk('base.d64'))
    rn.baseline = snap
    assert any('PICOTERM COM' in l for l in lines_of(snap)), lines_of(snap)
    return 'CP/M lists PICOTERM.COM on drive B'


def case_menu_nocard(rn):
    script = START + 's' + pad(20)
    snap = rn.run('nocard', script, end_frame(script, 60), rn.disk('nocard.d64'), card=False)
    text = lines_of(snap)
    assert text[0].startswith(' PICOTERM-128 1.0'), text[0]
    assert 'Card     PICOTRON/232/W at DE00h: not found' in text[2], text[2]
    return 'menu up, no card reported at DE00h'


def case_quit_restores(rn):
    script = START + 'q' + pad(10)
    snap = rn.run('quit', script, end_frame(script, 60), rn.disk('quit.d64'))
    text = lines_of(snap)
    assert any('CP/M 3.0 On the Commodore 128' in l for l in text), text
    assert any(l.startswith('A>b:picoterm') for l in text), text
    base = rn.baseline
    assert snap.vdc_bytes(0x3800, 0x800) == base.vdc_bytes(0x3800, 0x800), 'font 128-255 not restored'
    for reg, mask in ((10, 0xFF), (11, 0xFF), (24, 0x7F), (26, 0xFF), (28, 0xFF)):
        assert snap.regs[reg] & mask == base.regs[reg] & mask, \
            f'R{reg} {snap.regs[reg]:02X} != {base.regs[reg]:02X}'
    a = snap.regs[20] << 8 | snap.regs[21]
    assert snap.vdc_bytes(a, 80) == base.vdc_bytes(a, 80), 'attributes not restored'
    return 'CP/M screen, attributes, font and VDC registers restored'


def case_telnet(rn, host):
    target = f'127.0.0.1:{host.port}'
    script = START + 'c' + target + '\n' + pad(60) + 'page\n' + pad(60) + 'hello'
    before = len(host.conns)
    snap = rn.run('telnet', script, end_frame(script, 200), rn.disk('telnet.d64'))
    assert len(host.conns) == before + 1, 'no connection'
    log = host.conns[-1]
    rx = bytes(log['rx'])
    for want, what in ((bytes([IAC, WILL, 24]), 'WILL TTYPE'), (bytes([IAC, WILL, 31]), 'WILL NAWS'),
                       (bytes([IAC, DO, 1]), 'DO ECHO'), (bytes([IAC, DO, 3]), 'DO SGA')):
        assert want in rx, f'no {what}: {rx[:40]!r}'
    assert log['ttype'] == 'ANSI', log['ttype']
    assert log['naws'] == (80, 24), log['naws']
    assert log['lines'] == ['page', 'hello'], log['lines']
    assert b'hello\r\n' in rx, 'Return over Telnet should send CR LF'
    assert log['cpr'] == '\x1b[10;48R', repr(log['cpr'])
    text = lines_of(snap)
    rows = snap.text()
    assert text[0].startswith(' PICOTERM-128 TEST'), text[0]
    assert rows[0][1][1] & A_REV, 'blue background should show as reverse'
    assert rows[2][0][0] == 0xC9 and rows[3][0][0] == 0xBA, 'CP437 box corners'
    red = rows[3][1][1]
    assert text[3][1:4] == 'red' and red & 0x0F == 8, f'red: {red:02X}'
    ul = text[3].index('under')
    assert rows[3][1][ul] & A_UL, 'underline'
    bl = text[3].index('blink')
    assert rows[3][1][bl] & A_BLINK, 'blink'
    assert text[4].startswith('rev gbg') and rows[4][1][0] & A_REV, 'reverse'
    g = rows[4][1][4]
    assert g & A_REV and g & 0x0F == 4, f'green background: {g:02X}'
    assert rows[5][0][:3] == bytes([0xDA, 0xC4, 0xBF]), 'DEC line drawing'
    assert text[9][39:47] == 'at 10,40', text[9]
    assert all(attr & A_ALT for _, attrs in rows for attr in attrs), 'attribute bit 7 (ASCII font)'
    assert text[19].rstrip() == '>', f'local echo should be off: {text[19]!r}'
    assert text[20].startswith('GOT HELLO'), text[20]
    assert 'Telnet ' + target in text[24], text[24]
    return 'negotiation (TTYPE ANSI, NAWS 80x24), ANSI page, CPR, keys'


def case_closed(rn, host):
    target = f'127.0.0.1:{host.port}'
    script = START + 'c' + target + '\n' + pad(60) + 'bye'
    snap = rn.run('closed', script, end_frame(script, 150), rn.disk('closed.d64'))
    assert host.conns[-1]['lines'] == ['bye'], host.conns[-1]['lines']
    text = '\n'.join(lines_of(snap))
    assert 'Goodbye' in text and '*** Connection closed - press a key ***' in text, text
    return 'host closing reported'


def case_refused(rn, host):
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    script = START + f'c127.0.0.1:{port}'          # 1986's Return dials
    snap = rn.run('refused', script, end_frame(script, 150), rn.disk('refused.d64'))
    text = '\n'.join(lines_of(snap))
    assert 'Connection refused.' in text, text
    return 'refused connection reported'


def case_flood(rn, host):
    target = f'127.0.0.1:{host.port}'
    script = START + 'c' + target + '\n' + pad(60) + 'flood'
    start = end_frame(script, 0)
    disk = rn.disk('flood.d64')
    got = []
    for k, at in enumerate((start + 100, start + 300)):
        for retry in range(4):
            snap = rn.run(f'flood{k}', script, at, disk)
            rows = picoterm_rows(snap, rn.com)
            if rows:
                break
            at += 2                     # mid-scroll: a little later
        nums = flood_numbers(rows)
        assert nums, 'flood lines damaged on screen'
        if len(nums) > 1 and nums[-1] == nums[0] - 1:
            nums.pop()          # caught mid-scroll: the old top row, not yet blanked
        assert nums == list(range(nums[0], nums[0] + len(nums))), f'lines out of order: {nums}'
        assert 0 < nums[-1] < FLOOD_LINES, f'frame {at} is not inside the flood ({nums[-1]})'
        got.append((at, nums[-1]))
    (f1, n1), (f2, n2) = got
    rate = (n2 - n1) * len(flood_line(1)) * PAL_HZ / (f2 - f1)
    snap = rn.run('flood-end', script, start + 2500, disk)
    text = lines_of(snap)
    nums = flood_numbers(text[:23])
    assert nums and nums[-1] == FLOOD_LINES and nums == list(range(nums[0], FLOOD_LINES + 1)), \
        f'tail of the flood: {nums}'
    assert text[23].rstrip() == '>', text[23]
    rn.results['flood_bytes_per_second'] = round(rate)
    return (f'{FLOOD_LINES} lines of {len(flood_line(1))} bytes, tail intact; '
            f'{rate:,.0f} bytes/s rendered (modem line 230400 bps)')


def case_options(rn):
    disk = rn.disk('options.d64')
    script = START + 'o' + pad(20) + 'i' + pad(10) + 'w' + pad(30)
    snap = rn.run('options', script, before_return(script), disk)
    text = '\n'.join(lines_of(snap))
    assert 'Settings saved to PICOTERM.CFG.' in text, text
    cfg = build.cpmdisk.read_files(disk.read_bytes())['PICOTERM.CFG'].split(b'\x1a')[0]
    keys = dict(l.split('=', 1) for l in cfg.decode().split('\r\n') if '=' in l)
    assert keys.get('THEME') == '1' and keys.get('PEN') == '5', keys
    script = START + 'o' + pad(20)
    snap = rn.run('options2', script, before_return(script), disk)
    line = next(l for l in lines_of(snap) if 'Theme' in l)
    assert 'green' in line, line
    return 'theme stepped, saved to B:PICOTERM.CFG, read back on the next start'


def case_rs232(rn):
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    lines = 300
    peer = SerialPeer(port, lines)
    peer.start()
    disk = rn.disk('rs232.d64', {'LINK': 1, 'BAUD': 8, 'FLOW': 0})
    script = START + 'c' + pad(20) + 'hello\n' + pad(20) + 'flood'
    snap = rn.run('rs232', script, end_frame(script, 1000), disk, db9_port=port)
    rx = bytes(peer.rx)
    assert peer.lines[:2] == ['hello', 'flood'], peer.lines
    assert b'hello\r' in rx and b'hello\r\n' not in rx, 'Return over RS232 should send CR'
    text = lines_of(snap)
    nums = flood_numbers(text[:23])
    assert nums and nums[-1] == lines and nums == list(range(nums[0], lines + 1)), f'tail: {nums}'
    assert 'RS232 115200 8N1' in text[24], text[24]
    return f'DB9 at 115200 baud, no flow control: keys, CR, {lines} lines, tail intact'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('emu')
    ap.add_argument('cpm')
    ap.add_argument('--rom')
    ap.add_argument('--wrap')
    ap.add_argument('--json', default=str(ROOT / 'review' / '1986-tests.json'))
    ap.add_argument('--keep', action='store_true', help='keep the work folder')
    ap.add_argument('cases', nargs='*', help='run only these cases')
    args = ap.parse_args()
    rn = Runner(args)
    rn.results = {}
    host = Host(telnet_handler)
    host.start()
    cases = [('baseline', lambda: case_baseline(rn)),
             ('menu_nocard', lambda: case_menu_nocard(rn)),
             ('quit_restores', lambda: case_quit_restores(rn)),
             ('options', lambda: case_options(rn)),
             ('telnet', lambda: case_telnet(rn, host)),
             ('closed', lambda: case_closed(rn, host)),
             ('refused', lambda: case_refused(rn, host)),
             ('flood', lambda: case_flood(rn, host)),
             ('rs232', lambda: case_rs232(rn))]
    report, failed = [], 0
    for name, fn in cases:
        if args.cases and name not in args.cases and name != 'baseline':
            continue
        t = time.time()
        try:
            detail, ok = fn(), True
        except Exception as e:      # noqa: BLE001  (report and go on)
            detail, ok = f'{type(e).__name__}: {e}', False
            failed += 1
        report.append({'case': name, 'pass': ok, 'detail': detail, 'seconds': round(time.time() - t, 1)})
        print(f'{"PASS" if ok else "FAIL"}  {name:14} {detail}', flush=True)
    host.close()
    if not args.cases:
        Path(args.json).write_text(json.dumps({
            'program': 'PICOTERM.COM', 'bytes': len(rn.com),
            'emulator': '1986, C128DCR PAL, 64 KB VDC, PICOTRON/232/W card at DE00h',
            'cases': report, **rn.results}, indent=2) + '\n')
    if not args.keep:
        shutil.rmtree(rn.work, ignore_errors=True)
    else:
        print('work folder:', rn.work)
    print(f'{len(report) - failed}/{len(report)} passed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
