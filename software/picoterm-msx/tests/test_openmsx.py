#!/usr/bin/env python3
"""PICOTERM MSX tests in openMSX, with the openMSXnet TCP/IP UNAPI bridge.

    python3 tests/test_openmsx.py OPENMSXNET DOS [--wrap CMD] [--json PATH]

OPENMSXNET is an openMSXnet build: the openmsx binary and its share/ folder.
The Philips NMS 8250 and Nextor 2.1 SunriseIDE ROMs must be where openMSX
finds system ROMs (share/systemroms or ~/.openMSX/share/systemroms). DOS
holds NEXTOR.SYS, COMMAND2.COM and UNAPINET.COM. --wrap runs openMSX through
a command, such as "distrobox enter BOX --" where its libraries live.

Each run boots Nextor from a host folder (DirAsDSK) holding dist/PICOTERM.COM,
types at the MSX keyboard at set emulated times, and reads the screen back
from VRAM: the TEXT 2 name table and the blink table PICOTERM highlights
with. A scripted Telnet server and a raw TCP server on localhost play the
hosts. openMSX has no 16550, so the RS232 path is not covered.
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
IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
FLOOD_LINES = 1000
FLOOD_TEXT = b'The quick brown fox jumps over the lazy dog; PICOTERM MSX throughput test.'

# MSX keyboard matrix: (row, bit mask)
K_RETURN, K_ESC, K_BS, K_TAB, K_SELECT = (7, 0x80), (7, 0x04), (7, 0x20), (7, 0x08), (7, 0x40)
K_UP, K_DOWN, K_LEFT, K_RIGHT = (8, 0x20), (8, 0x40), (8, 0x10), (8, 0x80)
K_HOME, K_INS, K_DEL = (8, 0x02), (8, 0x04), (8, 0x08)
K_SHIFT, K_CTRL, K_F1, K_C = (6, 0x01), (6, 0x02), (6, 0x20), (3, 0x01)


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
        self.conns = []                 # [bytearray received, closed by peer]

    def run(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            log = {'rx': bytearray(), 'eof': False}
            self.conns.append(log)
            threading.Thread(target=self.handler, args=(c, log), daemon=True).start()


def telnet_handler(c, log):
    c.sendall(bytes([IAC, DO, 31, IAC, DO, 24, IAC, WILL, 1, IAC, WILL, 3, IAC, SB, 24, 1, IAC, SE]))
    c.sendall(b'Welcome to the PICOTERM MSX test server\r\nType page, scroll, flood or bye.\r\n> ')
    line = b''
    pending = b''
    esc = 0                             # inside an escape sequence: not echoed
    while True:
        try:
            d = c.recv(4096)
        except OSError:
            return
        if not d:
            log['eof'] = True
            return
        log['rx'] += d
        d = pending + d
        pending = b''
        out = b''
        i = 0
        while i < len(d):
            b = d[i]
            if b == IAC:
                if i + 1 >= len(d):
                    pending = d[i:]
                    break
                if d[i + 1] == SB:
                    j = d.find(bytes([IAC, SE]), i)
                    if j < 0:
                        pending = d[i:]
                        break
                    i = j + 2
                else:
                    i += 3
                continue
            i += 1
            if esc:                     # keys and replies such as CPR
                esc = 2 if esc == 1 and b in (0x5B, 0x4F) else 0 if esc == 1 or 0x40 <= b <= 0x7E else 2
                continue
            if b == 27:
                esc = 1
                continue
            if b in (0, 10):
                continue
            if b != 13:                 # echo what prints
                if 32 <= b < 127:
                    line += bytes([b])
                    out += bytes([b])
                continue
            out += b'\r\n'
            cmd = line.decode('latin-1').strip()
            line = b''
            if cmd == 'scroll':
                out += b''.join(b'scroll line %d of 100\r\n' % n for n in range(1, 101))
            elif cmd == 'flood':
                out += b''.join(b'%04d %s\r\n' % (n, FLOOD_TEXT) for n in range(FLOOD_LINES)) + b'FLOOD DONE\r\n'
            elif cmd == 'page':
                out += ansi_page()
            elif cmd == 'bye':
                c.sendall(out + b'Goodbye.\r\n')
                time.sleep(0.3)
                c.close()
                return
            out += b'> '
        if out:
            c.sendall(out)


def raw_handler(c, log):
    c.sendall(b'RAW SERVER\r\n\xff\xfb\x01X\r\n')
    while True:
        try:
            d = c.recv(4096)
        except OSError:
            return
        if not d:
            log['eof'] = True
            return
        log['rx'] += d


def ansi_page():
    e = '\x1b['
    s = e + '2J' + e + 'H' + e + '7m PICOTERM MSX test page ' + e + '0m\r\n'
    s += 'Plain, ' + e + '7mreverse' + e + '27m, ' + e + '1mbold' + e + '22m, ' + e + '47mwhite bg' + e + '49m.\r\n'
    s += '\xc9' + '\xcd' * 6 + '\xbb\r\n'
    s += '\x1b(0lqqk\x1b(B DEC\r\n'
    s += e + '10;40HAt row 10 col 40' + e + '12;1H'
    s += 'Shades \xb0\xb1\xb2\xdb accents \x82\x85\x8a\x97'
    s += e + '20;1H' + 'Line 20' + e + '0J' + e + '22;5H' + e + '7mrow 22' + e + 'm'
    s += e + '15;1HABCDEFGH' + e + '15;3H' + e + '2P' + e + '15;1H' + e + '1@'
    s += e + '24;1H' + e + '6n'
    return s.encode('latin-1')


# ----------------------------------------------------------------- openMSX
class Timeline:
    """Steps at emulated times, scheduled once PICOTERM's menu shows."""

    def __init__(self):
        self.t = 0.5
        self.tcl = []
        self.dumps = []

    def at(self, code, advance=0.0):
        self.tcl.append(f'after time {self.t:.2f} {{ {code} }}')
        self.t += advance

    def wait(self, s):
        self.t += s

    def type(self, text, cr=False):
        esc = text.replace('\\', '\\\\').replace('"', '\\"').replace('[', '\\[').replace('$', '\\$')
        self.at(f'type "{esc}{chr(92) + "r" if cr else ""}"', 0.25 + 0.12 * (len(text) + cr))

    def key(self, rk, hold=0.12, gap=0.3, mod=None):
        row, mask = rk
        if mod:
            self.at(f'keymatrixdown {mod[0]} {mod[1]}', 0.1)
        self.at(f'keymatrixdown {row} {mask}', hold)
        self.at(f'keymatrixup {row} {mask}', 0.05)
        if mod:
            self.at(f'keymatrixup {mod[0]} {mod[1]}')
        self.t += gap

    def dump(self, name, out):
        self.dumps.append(name)
        self.at(f'''set f [open {{{out}/{name}.dump}} w]
  binary scan [debug read_block VRAM 0 2160] H* n
  binary scan [debug read_block VRAM 0x0A00 270] H* b
  puts $f $n; puts $f $b
  puts $f "[vdpreg 7] [vdpreg 12] [vdpreg 13] [vdpreg 9]"
  close $f''', 0.1)

    def until(self, text, out, limit=60):
        """Jiffies from now until text shows in VRAM (written to until.txt)."""
        self.at(f'''set ::j0 [peek16 0xFC9E]
  proc ::poll {{}} {{
    binary scan [debug read_block VRAM 0 2000] a* d
    if {{[string first "{text}" $d] >= 0}} {{
      set f [open {{{out}/until.txt}} w]
      puts $f [expr {{([peek16 0xFC9E] - $::j0) & 0xFFFF}}]
      close $f
    }} else {{ after time 0.02 ::poll }}
  }}
  ::poll''')

    def script(self, throttle):
        steps = '\n'.join('  ' + s for s in self.tcl)
        return f'''set throttle {"on" if throttle else "off"}
proc ::steps {{}} {{
{steps}
  after time {self.t + 1:.2f} exit
}}
proc ::ready {{}} {{
  binary scan [debug read_block VRAM 0 80] a* d
  if {{[string first "PICOTERM MSX" $d] >= 0}} {{ ::steps }} else {{ after time 0.1 ::ready }}
}}
after time 4 ::ready
after time 400 exit
'''


class Screen:
    def __init__(self, path):
        n, b, regs = path.read_text().split('\n')[:3]
        self.names, self.blink = bytes.fromhex(n), bytes.fromhex(b)
        self.r7, self.r12, self.r13, self.r9 = (int(x) for x in regs.split())

    def row(self, r):
        return self.names[r * 80:(r + 1) * 80]

    def text(self, r):
        return ''.join(chr(c) if 32 <= c < 127 else '\x00' for c in self.row(r)).rstrip()

    def hl(self, r, c):
        return bool(self.blink[r * 10 + c // 8] & (0x80 >> (c % 8)))

    def hl_span(self, r):
        """Columns highlighted in row r, as text: '0-23,40'."""
        cols = [c for c in range(80) if self.hl(r, c)]
        spans, start = [], None
        for i, c in enumerate(cols):
            if start is None:
                start = c
            if i + 1 == len(cols) or cols[i + 1] != c + 1:
                spans.append(f'{start}' if start == c else f'{start}-{c}')
                start = None
        return ','.join(spans)

    def show(self):
        return '\n'.join(f'{r:2}|{self.text(r)}' for r in range(26))


def run_openmsx(args, disk, tl, out, network, throttle):
    script = out / 'run.tcl'
    script.write_text(tl.script(throttle))
    share = Path(args.openmsx) / 'share'
    exts = ['-ext', 'unapinet', '-ext', 'ram512k'] if network else []
    cmd = ['env', '-u', 'DISPLAY', '-u', 'WAYLAND_DISPLAY', f'OPENMSX_SYSTEM_DATA={share}',
           'SDL_AUDIODRIVER=dummy', 'SDL_VIDEODRIVER=dummy', str(Path(args.openmsx) / 'openmsx'),
           '-machine', 'Philips_NMS_8250', '-ext', 'SunriseIDE_Nextor', '-diska', str(disk), *exts,
           '-command', 'set renderer none', '-script', str(script)]
    full = shlex.split(args.wrap) + ['sh', '-c', shlex.join(cmd)] if args.wrap else cmd
    r = subprocess.run(full, capture_output=True, text=True, timeout=600)
    missing = [d for d in tl.dumps if not (out / f'{d}.dump').exists()]
    if missing:
        sys.exit(f'openMSX run incomplete (missing {missing}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}')
    return {d: Screen(out / f'{d}.dump') for d in tl.dumps}


def make_disk(args, work, cfg, network):
    disk = work / 'disk'
    if disk.exists():
        shutil.rmtree(disk)
    disk.mkdir(parents=True)
    names = ['NEXTOR.SYS', 'COMMAND2.COM'] + (['UNAPINET.COM'] if network else [])
    for n in names:
        shutil.copy(Path(args.dos) / n, disk / n)
    shutil.copy(ROOT / 'dist' / 'PICOTERM.COM', disk / 'PICOTERM.COM')
    (disk / 'AUTOEXEC.BAT').write_bytes(('UNAPINET\r\n' if network else '').encode() + b'PICOTERM\r\n')
    if cfg is not None:
        (disk / 'PICOTERM.CFG').write_bytes(cfg.encode())
    return disk


# ------------------------------------------------------------------- cases
class Results:
    def __init__(self):
        self.cases = []

    def case(self, name, checks, screen=None):
        failed = [what for what, ok in checks if not ok]
        self.cases.append({'case': name, 'result': 'FAIL' if failed else 'PASS', 'failed': failed})
        print(f"{'FAIL' if failed else 'PASS'}  {name}")
        for what in failed:
            print(f'      {what}')
        if failed and screen is not None:
            print(screen.show())


def run_local(args, work, res):
    """No network: menus, settings saved and reloaded, quitting."""
    out = work / 'local'
    out.mkdir()
    disk = make_disk(args, work, None, network=False)
    tl = Timeline()
    tl.dump('menu', out)
    tl.type('c')
    tl.dump('nounapi', out)
    tl.type('x')
    tl.type('o')
    tl.dump('options', out)
    for k in 'mbyyueln':
        tl.type(k)
    tl.type('k')
    tl.type('i')
    tl.type('F')
    tl.dump('changed', out)
    tl.type('w')
    tl.wait(1.5)
    tl.dump('saved', out)
    tl.key(K_ESC)
    tl.dump('serialmenu', out)
    tl.type('c')
    tl.dump('nouart', out)
    tl.type('x')
    tl.type('q')
    tl.wait(8)
    tl.dump('dos', out)
    tl.type('PICOTERM', cr=True)
    tl.wait(4)
    tl.type('o')
    tl.dump('reloaded', out)
    s = run_openmsx(args, disk, tl, out, network=False, throttle=False)

    m = s['menu']
    res.case('Main menu without network', [
        ('title bar', m.text(0).startswith(' PICOTERM MSX 1.0') and m.hl_span(0) == '0-79'),
        ('no UNAPI line', m.text(2) == '  Network  no TCP/IP UNAPI implementation found'),
        ('no 16550 line', m.text(3) == '  Serial   16550 at port 80h: not found'),
        ('status bar', m.text(25).startswith(' In a session: F1 or SELECT') and m.hl_span(25) == '0-79'),
        ('TEXT 2 colours: white on black, swapped for highlight', (m.r7, m.r12, m.r13) == (0xF1, 0x1F, 0xF0)),
        ('212 lines', m.r9 & 0x80 == 0x80)], m)
    res.case('Connect without UNAPI explains', [
        ('message', s['nounapi'].text(23).startswith(' No TCP/IP UNAPI implementation: install one'))],
        s['nounapi'])
    o, c = s['options'], s['changed']
    res.case('Configuration page', [
        ('defaults', [o.text(r)[22:] for r in (3, 4, 10, 11, 12, 13, 16, 17, 18)] ==
         ['TCP/IP (UNAPI)', 'on', 'ANSI', 'auto', 'auto', '127', 'white', '15 white', ' 1 black']),
        ('section headers highlighted', o.hl_span(2) == '2-13' and o.hl_span(9) == '2-11'),
        ('RS232 settings shown', [c.text(r)[22:] for r in (3, 4, 5, 6, 7)] ==
         ['RS232', '19200', 'RTS/CTS', '20h: not found', '8N1']),
        ('terminal settings stepped', [c.text(r)[22:] for r in (10, 11, 12, 13)] == ['ASCII', 'on', 'CR', 'BS']),
        ('theme and SHIFT steps back', [c.text(r)[22:] for r in (16, 17, 18)] ==
         ['custom', ' 2 medium green', ' 1 black']),
        ('colours applied', (c.r7, c.r12) == (0x21, 0x12))], c)
    res.case('Settings saved', [
        ('message', s['saved'].text(23) == ' Settings saved to PICOTERM.CFG.'),
        ('file', saved_config(disk) == {'EMUL': '1', 'ECHO': '1', 'RETURN': '1', 'DEL': '1', 'BAUD': '5',
                                         'THEME': '5', 'TELNET': '1', 'PEN': '2', 'PAPER': '1', 'LINK': '1',
                                         'FLOW': '2', 'PORT': '1', 'HOST': ''}),
        ('CR LF lines', crlf_only(disk))], s['saved'])
    sm = s['serialmenu']
    res.case('RS232 menu and missing UART', [
        ('menu entry', sm.text(6) == '  C  Open the RS232 terminal'),
        ('line', sm.text(19) == '  RS232 line: 19200 baud, 8N1, RTS/CTS flow control'),
        ('serial status', sm.text(3) == '  Serial   16550 at port 20h: not found'),
        ('no UART message', s['nouart'].text(23).startswith(' No 16550 answers at that port'))], sm)
    d, r = s['dos'], s['reloaded']
    res.case('Quit restores DOS, settings reload', [
        ('DOS prompt', b':\\>' in d.names[:960]),
        ('blink off after quit', d.r13 == 0),
        ('BIOS screen back (192 lines)', d.r9 & 0x80 == 0),
        ('reloaded values', [r.text(row)[22:] for row in (3, 4, 10, 16, 17)] ==
         ['RS232', '19200', 'ASCII', 'custom', ' 2 medium green'])], r)


def saved_config(disk):
    files = [p for p in disk.iterdir() if p.name.upper() == 'PICOTERM.CFG']
    if len(files) != 1:
        return None
    return dict(line.split('=', 1) for line in files[0].read_bytes().decode('ascii').split('\r\n') if line)


def crlf_only(disk):
    data = [p for p in disk.iterdir() if p.name.upper() == 'PICOTERM.CFG'][0].read_bytes()
    return data.endswith(b'\r\n') and b'\n' not in data.replace(b'\r\n', b'') and b'\r' not in data.replace(b'\r\n', b'')


def run_network(args, work, res, record):
    """openMSXnet: Telnet, keys, ANSI, scrolling, speed, close, refusal, raw TCP."""
    out = work / 'net'
    out.mkdir()
    tn, raw = Host(telnet_handler), Host(raw_handler)
    tn.start()
    raw.start()
    closed = socket.socket()
    closed.bind(('127.0.0.1', 0))
    closed_port = closed.getsockname()[1]
    closed.close()
    disk = make_disk(args, work, f'LINK=0\r\nHOST=localhost:{tn.port}\r\n', network=True)
    tl = Timeline()
    tl.dump('menu', out)
    tl.type('c')
    tl.dump('prompt', out)
    tl.key(K_RETURN)
    tl.wait(2)
    tl.dump('banner', out)
    for k in (K_UP, K_DOWN, K_RIGHT, K_LEFT, K_HOME, K_INS, K_DEL, K_BS, K_TAB, K_ESC):
        tl.key(k)
    tl.key(K_C, mod=K_CTRL)
    for k in (K_UP, K_DOWN, K_LEFT, K_RIGHT):
        tl.key(k, mod=K_SHIFT)
    tl.wait(0.5)
    tl.type('', cr=True)
    tl.wait(0.5)
    tl.at('set ::mark1 1')
    tl.type('hello', cr=True)
    tl.wait(1)
    tl.dump('hello', out)
    tl.type('page', cr=True)
    tl.wait(1.5)
    tl.dump('page', out)
    tl.type('scroll', cr=True)
    tl.wait(3)
    tl.dump('scroll', out)
    tl.type('flood', cr=True)
    tl.until('FLOOD DONE', out)
    tl.wait(12)
    tl.dump('flood', out)
    tl.key(K_F1)
    tl.dump('bar', out)
    tl.type('m')
    tl.dump('barascii', out)
    tl.type('m')
    tl.key(K_ESC)
    tl.dump('resumed', out)
    tl.type('bye', cr=True)
    tl.wait(2)
    tl.dump('closed', out)
    tl.type('x')
    tl.wait(1)
    tl.type('c')
    tl.key(K_BS, hold=3.5)
    tl.type(f'127.0.0.1:{closed_port}', cr=True)
    tl.wait(3)
    tl.dump('refused', out)
    tl.type('x')
    tl.type('o')
    tl.type('x')
    tl.dump('rawopt', out)
    tl.key(K_ESC)
    tl.type('c')
    tl.key(K_BS, hold=3.5)
    tl.type(f'127.0.0.1:{raw.port}', cr=True)
    tl.wait(2)
    tl.type('abc', cr=True)
    tl.wait(1)
    tl.dump('raw', out)
    tl.key(K_F1)
    tl.type('d')
    tl.wait(1)
    tl.dump('hungup', out)
    s = run_openmsx(args, disk, tl, out, network=True, throttle=True)
    tx = bytes(tn.conns[0]['rx']) if tn.conns else b''

    m = s['menu']
    res.case('UNAPI found through the RAM helper', [
        ('network line', m.text(2).startswith('  Network  openMSX TCP/IP Bridge  network open  IP ')),
        ('last host', m.text(19) == f'  Last host: localhost:{tn.port}')], m)
    p = s['prompt']
    res.case('Host prompt filled with the last host', [
        ('prompt', p.text(21) == f'  Host or IP[:port]: localhost:{tn.port}'),
        ('cursor cell', p.hl_span(21) == str(21 + len(f'localhost:{tn.port}')))], p)
    neg = bytes([IAC, WILL, 31, IAC, SB, 31, 0, 80, 0, 25, IAC, SE, IAC, WILL, 24, IAC, DO, 1, IAC, DO, 3])
    b = s['banner']
    res.case('Telnet by host name: negotiation and banner', [
        ('NAWS 80x25, TTYPE, ECHO, SGA', tx.startswith(neg)),
        ('terminal type ANSI', bytes([IAC, SB, 24, 0]) + b'ANSI' + bytes([IAC, SE]) in tx),
        ('banner', [b.text(r) for r in range(3)] ==
         ['Welcome to the PICOTERM MSX test server', 'Type page, scroll, flood or bye.', '>']),
        ('session bar', b.text(25).startswith(f' PICOTERM  Telnet localhost:{tn.port}') and
         b.text(25).endswith('F1/SELECT menu') and b.hl_span(25) == '0-79')], b)
    keys = (b'\x1b[A\x1b[B\x1b[C\x1b[D\x1b[H\x1b[2~\x1b[3~\x7f\t\x1b\x03'
            b'\x1b[5~\x1b[6~\x1b[H\x1b[F\r\n')
    start = tx.find(b'\x1b[A')
    res.case('Keys', [('cursor, editing, control, SHIFT+cursor, Return', tx[start:start + len(keys)] == keys)])
    h = s['hello']
    res.case('Typing with the server echoing', [
        ('sent', b'hello\r\n' in tx),
        ('shown once', sum(h.text(r) == '> hello' for r in range(25)) == 1)], h)
    pg = s['page']
    row2 = pg.row(2)
    res.case('ANSI page', [
        ('reverse title', pg.text(0) == ' PICOTERM MSX test page' and pg.hl_span(0) == '0-23'),
        ('reverse word and light background', pg.text(1) == 'Plain, reverse, bold, white bg.' and
         pg.hl_span(1) == '7-13,22-29'),
        ('CP437 box', row2[:8] == bytes([0xC9] + [0xCD] * 6 + [0xBB])),
        ('DEC line drawing', pg.row(3)[:4] == bytes([0xDA, 0xC4, 0xC4, 0xBF]) and pg.text(3)[4:] == ' DEC'),
        ('CUP', pg.text(9) == ' ' * 39 + 'At row 10 col 40'),
        ('CP437 shades and accents', pg.row(11)[:24] == b'Shades \xb0\xb1\xb2\xdb accents \x82\x85\x8a\x97'),
        ('DCH and ICH', pg.text(14) == ' ABEFGH'),
        ('ED below', all(pg.text(r) == '' for r in (20, 22, 24)) and pg.text(23) == '>'),
        ('highlight run', pg.text(21) == '    row 22' and pg.hl_span(21) == '4-9'),
        ('cursor position report', b'\x1b[24;1R' in tx)], pg)
    sc = s['scroll']
    res.case('Scrolling 100 lines', [
        ('last lines', [sc.text(r) for r in range(24)] == [f'scroll line {n} of 100' for n in range(77, 101)]),
        ('prompt', sc.text(24) == '>')], sc)
    fl = s['flood']
    until = out / 'until.txt'
    jiffies = int(until.read_text()) if until.exists() else 0
    size = FLOOD_LINES * (len(FLOOD_TEXT) + 7) + 12
    rate = round(size * 50 / jiffies) if jiffies else 0
    record.update({'flood_bytes': size, 'flood_jiffies_50hz': jiffies, 'bytes_per_second': rate})
    res.case(f'Flood of {size} bytes ({rate} bytes/s)', [
        ('finished', jiffies > 0),
        ('last lines', [fl.text(r) for r in range(23)] ==
         [f'{n:04d} {FLOOD_TEXT.decode()}' for n in range(FLOOD_LINES - 23, FLOOD_LINES)]),
        ('end marker', fl.text(23) == 'FLOOD DONE' and fl.text(24) == '>')], fl)
    br = s['bar']
    res.case('Session bar', [
        ('bar', br.text(25) == ' D hang up  E echo:auto  N Return:auto  B BS:127  M ANSI  F1/ESC back'),
        ('M switches to ASCII', s['barascii'].text(25).endswith('M ASCII  F1/ESC back')),
        ('ESC resumes', s['resumed'].text(25).startswith(' PICOTERM  Telnet'))], br)
    cl = s['closed']
    res.case('Host closes', [
        ('message', any(cl.text(r) == '*** Connection closed - press a key ***' for r in range(25))),
        ('goodbye shown', any(cl.text(r) == 'Goodbye.' for r in range(25)))], cl)
    rf = s['refused']
    # openMSXnet reports a refused connect as CLOSED with reason 6, not RST
    res.case('Connection refused', [('message', rf.text(23).startswith((' Connection refused.',
                                                                       ' Could not connect.')))], rf)
    rw = s['raw']
    rtx = bytes(raw.conns[0]['rx']) if raw.conns else b''
    res.case('Raw TCP', [
        ('option', s['rawopt'].text(4)[22:] == 'off'),
        ('IAC bytes shown, not obeyed', rw.text(0) == 'RAW SERVER' and rw.row(1)[:3] == b'\xff\xfbX'),
        ('nothing but the typed line sent', rtx == b'abc\r\n'),
        ('session bar', rw.text(25).startswith(f' PICOTERM  TCP 127.0.0.1:{raw.port}'))], rw)
    hu = s['hungup']
    res.case('Hang up', [
        ('back at the menu', hu.text(0).startswith(' PICOTERM MSX 1.0')),
        ('host saw the close', raw.conns and raw.conns[0]['eof'])], hu)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('openmsx')
    ap.add_argument('dos')
    ap.add_argument('--wrap', default='')
    ap.add_argument('--json', default=str(ROOT / 'review' / 'openmsx-tests.json'))
    ap.add_argument('--keep', action='store_true', help='keep the work folder')
    args = ap.parse_args()
    res, record = Results(), {}
    work = Path(tempfile.mkdtemp(prefix='picoterm-msx-test-'))
    try:
        run_local(args, work, res)
        run_network(args, work, res, record)
    finally:
        if args.keep:
            print('work folder', work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    passed = sum(c['result'] == 'PASS' for c in res.cases)
    print(f'{passed}/{len(res.cases)} passed')
    com = (ROOT / 'dist' / 'PICOTERM.COM').read_bytes()
    import hashlib
    Path(args.json).write_text(json.dumps({
        'picoterm_com_sha256': hashlib.sha256(com).hexdigest(),
        'machine': 'Philips NMS 8250 (MSX2, 50 Hz), Nextor 2.1 SunriseIDE, openMSXnet UNAPINET',
        'speed': record, 'cases': res.cases}, indent=2) + '\n')
    sys.exit(0 if passed == len(res.cases) else 1)


if __name__ == '__main__':
    main()
