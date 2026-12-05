#!/usr/bin/env python3
"""Run shipped Z80 routines against the captured PerryNet reference codec.
Firmware time/keyboard are stubbed; no RF or CPC electrical claims.
"""
import argparse
import ctypes as C
from collections import deque
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
spec=importlib.util.spec_from_file_location('reference',REPO/'firmware/pico-w/compat/perrynet/reference.py')
ref=importlib.util.module_from_spec(spec);sys.modules[spec.name]=ref;spec.loader.exec_module(ref)
symbols={row.split()[0].lower():int(row.split()[1][1:],16) for row in (ROOT/'review/symbols.txt').read_text().splitlines()}
R=C.CFUNCTYPE(C.c_uint8,C.c_uint16)
W=C.CFUNCTYPE(None,C.c_uint16,C.c_uint8)

class Machine:
    def __init__(self,lib):
        self.lib=lib;self.pending=deque();self.wire=bytearray();self.frames=[];self.controls=[];self.errors=[]
        self.io_times=[];self.rearm_cycles=0;self.missed_io=0
        self.serial=False;self.serial_tx=bytearray();self.serial_baud=115200
        self.baud_ack=lambda baud: ('\r\nSPEED:'+str(baud)+'\r\n').encode()
        self.handler=lambda f:ref.Frame(0x80,f.seq,f.channel,b'\0'+f.payload).encode()
        self.read_cb=R(self.read);self.write_cb=W(self.write)
        lib.setup(self.read_cb,self.write_cb)
        lib.memory.restype=C.POINTER(C.c_uint8)
        lib.output_bytes.restype=C.POINTER(C.c_uint8)
        lib.clock_cycles.restype=C.c_uint64
        self.mem=lib.memory()
        for name,addr in [('PICO4EWN.BIN',0x7000),('CHARSET.BIN',0x6800)]:self.put(addr,(ROOT/'dist'/name).read_bytes()[128:])
    def put(self,at,data):
        if isinstance(at,str):at=symbols[at]
        for i,v in enumerate(data):self.mem[at+i]=v
    def get(self,at,n=1):
        if isinstance(at,str):at=symbols[at]
        return bytes(self.mem[at:at+n])
    def bus_ready(self):
        # Deliberately simple delayed-rearm model, not an RP2040 simulation.
        # A cycle while unavailable floats high / drops the write.
        now=self.lib.clock_cycles()
        ready=not self.io_times or now-self.io_times[-1]>=self.rearm_cycles
        self.io_times.append(now)
        if not ready:self.missed_io+=1
        return ready
    def read(self,port):
        if not self.bus_ready():return 255
        if port==0xfbd1:return 255 if self.pending else 1
        if port==0xfbd0:return self.pending.popleft() if self.pending else 0
        self.errors.append(f'Unexpected read {port:04x}');return 255
    def write(self,port,value):
        try:
            if not self.bus_ready():return
            if port==0xfbd1:
                self.controls.append(value);self.pending.clear();self.wire.clear()
                if value in (32,33):self.serial=value==32
                rates={10:300,11:2400,12:9600,13:19200,14:38400,15:57600,16:115200,20:31250}
                if value in rates:
                    assert self.serial
                    self.serial_baud=rates[value];self.pending.extend(self.baud_ack(self.serial_baud))
                return
            assert port==0xfbd0,f'Unexpected write {port:04x}'
            if self.serial:self.serial_tx.append(value);return
            self.wire.append(value)
            if value==192 and len(self.wire)>1:
                bodies=list(ref.slip_feed([self.wire]))
                self.wire=bytearray([192])
                if bodies:
                    frame=ref.decode_body(bodies[0]);self.frames.append(frame)
                    self.pending.extend(self.handler(frame))
        except Exception as e:self.errors.append(str(e))
    def run(self,label,a=0,bc=0,hl=0,de=0,expected=0):
        result=self.lib.run(symbols[label],a<<8,bc,de,hl,2_000_000)
        assert not self.errors,self.errors
        assert result==expected,(label,result,hex(self.lib.reg(4)),self.output())
        af=self.lib.reg(0)
        return af>>8,bool(af&1),self.lib.reg(1),self.lib.reg(3)
    def output(self):return bytes(self.lib.output_bytes()[:self.lib.output_size()])
    def request(self,payload=b'',opcode=0x70):
        self.put(0x4000,payload)
        return self.run('pn_request',opcode,len(payload),0x4000)
    def keyboard(self,data):self.lib.keyboard(data,len(data))


def tests(lib):
    results=[]
    def passed(name):results.append({'test':name,'result':'PASS'})
    m=Machine(lib)
    for payload in [b'',b'123456789',bytes(range(256)),bytes(range(256))+bytes(range(255))]:
        a,carry,n,p=m.request(payload)
        assert (a,carry,n)==(0,False,len(payload)),(a,carry,n)
        assert m.get(p,n)==payload
    assert all(f.opcode==0x70 for f in m.frames)
    passed('binary PING, all byte values, max ACK, SLIP escapes and CRC')
    m.put('pn_seq',b'\xff');m.request(b'x');assert m.frames[-1].seq==1
    passed('sequence rollover skips zero')
    def interleaved(f):
        return ref.Frame(0x81,0,0,b'\x01').encode()+ref.Frame(0x80,(f.seq+1)&255,0,b'\0WRONG').encode()+ref.Frame(0x80,f.seq,2,b'\0WRONG').encode()+ref.Frame(0x80,f.seq,f.channel,b'\0OK').encode()
    m.handler=interleaved
    a,cf,n,p=m.request();assert not cf and m.get(p,n)==b'OK'
    passed('READY, stale sequence and unrelated channel ignored')
    m.handler=lambda f: ref.Frame(0x80,f.seq,f.channel,b'\x07').encode()
    assert m.request()[:2]==(7,True)
    m.handler=lambda f:b'';lib.clock_set(65530)
    assert m.request()[:2]==(128,True)
    lib.cancellation(1);assert m.request()[:2]==(131,True);lib.cancellation(0)
    passed('error ACK, finite timeout across tick wrap and cancellation')
    m.handler=lambda f: bytes([192])+b'\x01'*521+bytes([192])
    assert m.request()[:2]==(130,True)
    m.handler=lambda f:bytes([192,219,2,192])
    assert m.request()[:2]==(129,True)
    def corrupt(f):
        b=bytearray(ref.Frame(0x80,f.seq,0,b'\0ok').body_without_crc());return ref.slip_encode(b+b'\0\0')
    m.handler=corrupt;assert m.request()[:2]==(129,True)
    passed('oversize frame, bad SLIP escape and corrupt CRC rejected')
    # Model a 32 us rearm interval. It is an injected stress condition, not a
    # measured board latency. Also enforce >220 us spacing for ALL bus I/O.
    m=Machine(lib);m.rearm_cycles=128
    m.put('pn_bus_gap',b'\xc9')  # negative control: bypass only the new delay
    assert m.request()[:2]==(130,True) and m.missed_io>0
    m=Machine(lib);m.rearm_cycles=128
    for payload in [b'',bytes(range(256))+bytes(range(255))]:
        a,cf,n,p=m.request(payload)
        assert (a,cf,n)==(0,False,len(payload)) and m.get(p,n)==payload
    m.run('pn_select');m.run('pn_release')
    assert m.missed_io==0
    assert min(b-a for a,b in zip(m.io_times,m.io_times[1:]))>=880
    passed('paced status/data, writes and route controls with delayed bus rearm')
    m=Machine(lib);m.rearm_cycles=128;m.put('pn_gap_count',b'\x10')
    assert m.request(bytes(range(256))+bytes(range(255)))[:3]==(0,False,511)
    assert min(b-a for a,b in zip(m.io_times,m.io_times[1:]))>=260
    assert m.missed_io==0
    m.handler=lambda f:ref.slip_encode(bytes([1,128,f.seq,0,9,0,0,0,0]))
    assert m.request()[:2]==(130,True)
    assert m.get('pn_gap_count')==b'\x40' and m.get('pn_slowed')==b'\1'
    m.run('show_error');assert b'Safe speed restored' in m.output()
    assert m.get('pn_slowed')==b'\0'
    m.put('pn_gap_count',b'\x10');lib.cancellation(1)
    assert m.request()[:2]==(131,True) and m.get('pn_gap_count')==b'\x10'
    lib.cancellation(0)
    passed('Fast pacing, transport-error fallback to Safe and cancellation')
    # Verify the displayed evidence, including truncated header / no data,
    # overflow, contradictory length, and a valid but too-short HELLO ACK.
    cases=[
        (b'',128,b'stage=00 bytes=0000 declared=----',b'RX first 16 bytes: \r\n'),
        (bytes([192,1,128,192]),129,b'stage=00 bytes=0002 declared=----',b'01 80 '),
        (bytes([192])+b'\1'*521+bytes([192]),130,b'stage=02 bytes=0208 declared=0101',b'01 '*16),
        (ref.slip_encode(bytes([1,128,1,0,9,0,0,0,0])),130,b'stage=03 bytes=0009 declared=0009',b'01 80 01 00 09 00 00 00 00 '),
        (ref.Frame(0x80,1,0,b'\0x').encode(),130,b'stage=04 bytes=000A declared=0002',b'01 80 01 00 02 00 00 78 '),
    ]
    for response,error,details,prefix in cases:
        m=Machine(lib);m.handler=lambda f:response;m.run('entry')
        out=m.output()
        assert b'PICO4EWEN 1.0.0' in out and b'PerryNet HELLO failed' in out,out
        assert ('PerryNet error '+str(error)).encode() in out and details in out and prefix in out,out
        assert m.controls==[33,32]
    m=Machine(lib)
    assert m.request(bytes(513))[:2]==(130,True) and m.get('pn_length_stage')==b'\1'
    passed('HELLO failure hex dump, length stages, short ACK and RS232 cleanup')
    m=Machine(lib)
    for text,host,port in [('example.com','example.com',23),('192.0.2.1:65535','192.0.2.1',65535),('a:1','a',1),('a'*63+':23','a'*63,23)]:
        m.put('host_input',text.encode()+b'\0')
        assert not m.run('parse_host')[1],text
        n=m.get('open_payload')[0];body=m.get('open_payload',n+4)
        assert body==bytes([len(host)])+host.encode()+port.to_bytes(2,'little')+b'\3',body
    for text in ['',':23','a:','a:0','a:65536','a:999999','a:1:2','a b','a'*64]:
        m.put('host_input',text.encode()+b'\0');assert m.run('parse_host')[1],text
    passed('hostname/IP, default/custom port and invalid/overflow input')
    m=Machine(lib);sent=bytearray()
    def partial(f):
        assert f.opcode==0x32
        n=min(2,len(f.payload));sent.extend(f.payload[:n])
        return ref.Frame(0x80,f.seq,f.channel,bytes([0 if n==len(f.payload) else 8])+n.to_bytes(2,'little')).encode()
    m.handler=partial;m.put(0x4000,b'abcdefg')
    assert not m.run('tcp_send',bc=7,hl=0x4000)[1] and sent==b'abcdefg'
    m.handler=lambda f:ref.Frame(0x80,f.seq,f.channel,b'\x08\0\0').encode()
    assert m.run('tcp_send',bc=7,hl=0x4000)[1]
    passed('partial TCP_SEND honours accepted bytes and bounds zero progress')
    m=Machine(lib);sent=[]
    def send_ok(f):
        assert f.opcode==0x32
        sent.append(f.payload)
        return ref.Frame(0x80,f.seq,f.channel,b'\0'+len(f.payload).to_bytes(2,'little')).encode()
    m.handler=send_ok;lib.trap_print(symbols['printchar'])
    def feed(data):
        for b in data:m.run('tel_byte',a=b)
    feed(b'hello\xff\xfb\x01\xff\xfb\x01\xff\xfd\x1f\xff\xfd\x18')
    assert sent==[b'\xff\xfd\1',b'\xff\xfb\x1f',b'\xff\xfa\x1f\0P\0\x19\xff\xf0',b'\xff\xfb\x18'],sent
    feed(b'\xff\xfa\x18\x01\xff\xf0\xff\xffX')
    assert sent[-1]==b'\xff\xfa\x18\0ANSI\xff\xf0'
    assert m.output()==b'hello\xffX',m.output()
    feed(b'\xff\xfd\x63\xff\xfb\x63')
    assert sent[-2:]==[b'\xff\xfc\x63',b'\xff\xfe\x63']
    feed(b'\xff\xfa'+b'Z'*1000+b'\xff\xf0Y')
    assert m.output().endswith(b'XY') and m.get('tel_sb_len')[0]==8
    passed('byte-fragmented Telnet ECHO, NAWS, TTYPE, refusals, escaped IAC, bounded SB')
    m=Machine(lib)
    m.run('alloff')
    before=m.get('cursorblock',9)
    for b in b'\x1b['+b'1;'*100+b'2J':m.run('toscreen',a=b)
    assert m.get('cursorblock',9)==before
    for b in b'\x1b[2J\x1b[5;10H':m.run('toscreen',a=b)
    assert m.get('cursorposition',2)==bytes([4,9]),m.get('cursorposition',2)
    passed('ANSI parameter bound and cursor addressing in actual renderer')
    # Execute the entire receive/render loop, including a negotiation that
    # overwrites pn_rx while 256 bytes still await rendering in session_rx.
    for size in (0,1,255,256,257):
        m=Machine(lib);m.put('pn_channel',b'\1');lib.trap_print(symbols['printchar'])
        block=(b'\xff\xfb\1'+b'A'*253)[:size] if size<=256 else b'Z'*257
        count=0
        def chunk_reply(f):
            nonlocal count
            if f.opcode==0x35:
                assert f.payload==b'\0\1'
                count+=1
                if count==1:return ref.Frame(0x80,f.seq,1,b'\0'+block).encode()
                return ref.Frame(0x81,0,1,b'\x11').encode()+ref.Frame(0x80,f.seq,1,b'\0').encode()
            assert f.opcode==0x32
            return ref.Frame(0x80,f.seq,1,b'\0'+len(f.payload).to_bytes(2,'little')).encode()
        m.handler=chunk_reply;m.run('terminal')
        if size<=256:
            assert m.get('session_error')==b'\0'
            assert m.get('rx_remaining',2)==b'\0\0'
            if size>=3:assert b'A'*(size-3) in m.output() and any(f.opcode==0x32 for f in m.frames)
        else:assert m.get('session_error')==b'\1' and m.get('pn_error')==b'\x82'
    passed('TCP pulls of 0/1/255/256 bytes, negotiation buffer isolation, oversize rejection')
    m=Machine(lib);sent=[]
    def keyboard_reply(f):
        if f.opcode==0x35:return ref.Frame(0x80,f.seq,f.channel,b'\0').encode()
        assert f.opcode==0x32;sent.append(f.payload)
        return ref.Frame(0x80,f.seq,f.channel,b'\0'+len(f.payload).to_bytes(2,'little')).encode()
    m.handler=keyboard_reply;m.keyboard(b'A\r\xff\xf0\xf1\xf2\xf3\xfc');m.run('terminal')
    assert sent==[b'A',b'\r\n',b'\xff\xff',b'\x1b[A',b'\x1b[B',b'\x1b[D',b'\x1b[C'],sent
    passed('Wi-Fi keyboard retains Telnet IAC quoting, CRLF and ANSI arrows')
    # Full entry through menu, saved-network status and clean return to BASIC.
    m=Machine(lib)
    def menu_reply(f):
        if f.opcode==1:p=b'\0\4\0\2\10\2'+b'\x7f\0\0\0PerryNet Pico W\0'
        elif f.opcode==0x14:p=b'\3\1'+(-42).to_bytes(4,'little',signed=True)+bytes([192,0,2,20])+bytes(18)
        else:raise AssertionError(f)
        return ref.Frame(0x80,f.seq,f.channel,b'\0'+p).encode()
    m.handler=menu_reply;m.keyboard(b'q');m.run('entry')
    assert m.controls==[33,32] and b'IP 192.0.2.20' in m.output(),m.output()
    passed('complete entry/status/menu/quit restores RS232')
    m=Machine(lib);m.put('pn_gap_count',b'\x10');m.handler=menu_reply;m.keyboard(b'ffq');m.run('entry')
    assert m.output().count(b'Bus speed: Safe')==2 and m.output().count(b'Bus speed: Fast')==1
    assert m.get('pn_gap_count')==b'\x40' and m.controls==[33,32]
    m=Machine(lib)
    def fast_status_failure(f):
        if m.get('pn_gap_count')==b'\x10':
            return bytes([192])+b'\1'*521+bytes([192,192,1,128,255,255])
        return menu_reply(f)
    m.handler=fast_status_failure;m.keyboard(b'fsq');m.run('entry')
    assert m.controls==[33,33,32] and m.get('pn_gap_count')==b'\x40'
    assert m.output().count(b'Safe speed restored')==1
    assert m.output().count(b'IP 192.0.2.20')==2
    passed('menu F toggles Safe/Fast and startup always resets to Safe')
    for index,(baud,command) in enumerate([(300,10),(2400,11),(9600,12),(19200,13),(38400,14),(57600,15),(115200,16),(31250,20)]):
        m=Machine(lib);m.rearm_cycles=128
        m.put('serial_rate_index',bytes([index]));m.put('pn_gap_count',b'\x10')
        assert not m.run('serial_configure')[1]
        assert m.serial_baud==baud and m.controls==[32,command]
        assert not m.pending and not m.frames and not m.serial_tx
        assert m.get('pn_gap_count')==b'\x10'
        assert min(b-a for a,b in zip(m.io_times,m.io_times[1:]))>=880
    passed('RS232: all eight baud commands, exact acknowledgements, Safe setup and profile restoration')
    for ack,error in [(b'',1),(b'\r\nSPEED:115200\r\n',2),(b'\xff'*64,2),(b'\r\nSPEED:9600\r',1)]:
        m=Machine(lib);m.baud_ack=lambda baud:ack;m.put('pn_gap_count',b'\x10')
        lib.clock_set(65530)
        assert m.run('serial_configure')[1] and m.get('serial_error')==bytes([error])
        assert m.get('pn_gap_count')==b'\x10'
    m=Machine(lib);lib.cancellation(1)
    assert m.run('serial_configure')[1] and m.get('serial_error')==b'\3'
    lib.cancellation(0)
    passed('RS232: timeout across clock wrap, incorrect/truncated replies, floating FF and cancellation')
    m=Machine(lib);lib.trap_print(symbols['printchar'])
    incoming=bytes(range(256))
    m.baud_ack=lambda baud:b'\r\nSPEED:9600\r\n'+incoming
    assert not m.run('serial_configure')[1]
    collected=bytearray()
    for _ in range(8):
        _,_,n,p=m.run('serial_receive');assert n==32
        collected.extend(m.get(p,n));m.run('serial_render',bc=n,hl=p)
    assert collected==incoming and m.output()==incoming and not m.pending
    m.put(0x4000,incoming);m.run('serial_send',bc=256,hl=0x4000)
    assert m.serial_tx==incoming and not m.frames
    passed('RS232: all 256 byte values bypass framing/Telnet, bounded RX batches, no baud reply in display')
    for crlf in (0,1):
        for key,expected in [(13,b'\r\n' if crlf else b'\r'),(255,b'\xff'),(3,b'\3'),(27,b'\x1b'),(0xf0,b'\x1b[A'),(0xf1,b'\x1b[B'),(0xf2,b'\x1b[D'),(0xf3,b'\x1b[C')]:
            m=Machine(lib);m.serial=True;m.put('serial_crlf',bytes([crlf]))
            _,_,n,p=m.run('serial_key',a=key);m.run('serial_send',bc=n,hl=p)
            assert m.serial_tx==expected and m.output()==b''
        m=Machine(lib);m.serial=True;m.put('serial_crlf',bytes([crlf]));m.put('serial_echo',b'\1')
        lib.trap_print(symbols['printchar'])
        _,_,n,p=m.run('serial_key',a=13);m.run('serial_send',bc=n,hl=p)
        assert m.output()==b'\r\n' and m.serial_tx==(b'\r\n' if crlf else b'\r')
    passed('RS232: CR/CRLF, raw FF/control keys, ANSI arrows, local echo and local newline')
    m=Machine(lib);m.handler=menu_reply;lib.trap_print(symbols['printchar'])
    m.keyboard(b't7enchi\r\xfcqq');m.run('entry')
    assert m.serial_tx==b'hi\r\n' and m.serial_baud==115200
    assert m.controls==[33,32,32,16,33,32],m.controls
    assert b'RS232 open' in m.output() and m.output().count(b'IP 192.0.2.20')==2
    m=Machine(lib);m.handler=menu_reply;m.keyboard(b't\x11\x1809qq');m.run('entry')
    assert m.get('serial_rate_index')==b'\2' and m.controls==[33,32,33,32]
    passed('complete Wi-Fi -> serial settings/session -> Wi-Fi -> BASIC route switching')
    return results

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('emulator',type=Path);args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='pico4-test-') as td:
        so=Path(td)/'cpu.so'
        subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-shared','-fPIC','-I'+str(args.emulator/'src'),str(ROOT/'tests/cpu.c'),str(args.emulator/'src/z80.c'),'-o',str(so)],check=True)
        lib=C.CDLL(str(so));results=tests(lib)
    report={'scope':'Shipped Z80 binary on 1984 CPU core; controlled CPC firmware calls and reference-codec peer, not RF/electrical validation','binary_sha256':hashlib.sha256((ROOT/'dist/PICO4EWN.BIN').read_bytes()).hexdigest(),'tests':results}
    (ROOT/'review/client-tests.json').write_text(json.dumps(report,indent=2)+'\n')
    for item in results:print(item['test']+': PASS')

if __name__=='__main__':main()
