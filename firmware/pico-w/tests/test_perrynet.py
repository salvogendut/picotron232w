#!/usr/bin/env python3
"""Reference-wire conformance against production engine, raw backend and store.
The harness substitutes radio/lwIP callbacks and flash, not protocol behavior.
"""
import ctypes as C
import importlib.util
from pathlib import Path
import random
import sys

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('perrynet_reference', root/'compat/perrynet/reference.py')
ref = importlib.util.module_from_spec(spec); sys.modules[spec.name] = ref; spec.loader.exec_module(ref)
lib = C.CDLL(sys.argv[1])
for name in ('test_feed', 'test_tcp_rx', 'test_udp_rx'):
    getattr(lib, name).argtypes = [C.c_char_p, C.c_uint]
lib.test_read.argtypes = [C.c_void_p, C.c_uint]
seq = 0
checks = 0

def raw():
    b = C.create_string_buffer(8192)
    n = lib.test_read(b, len(b))
    return b.raw[:n]

def drain():
    return [ref.decode_body(b) for b in ref.slip_feed([raw()])]

def poll(ms=0):
    lib.test_poll(ms)
    return drain()

def feed(data, fragment=False):
    if fragment:
        for b in data: lib.test_feed(bytes([b]), 1)
    else:
        lib.test_feed(data, len(data))
        for _ in range(8): lib.test_poll(0)
    return drain()

def command(op, payload=b'', channel=0, status=0, fragment=False):
    global seq, checks
    seq = seq % 255 + 1
    frames = feed(ref.Frame(op, seq, channel, payload).encode(), fragment)
    acks = [f for f in frames if f.opcode == 0x80 and f.seq == seq]
    assert len(acks) == 1, (op, seq, frames)
    f = acks[0]
    assert f.channel == channel and f.payload[0] == status, (op, f)
    checks += 1
    return f.payload[1:]

def boot():
    lib.test_boot(); lib.test_mode(1)
    frames = drain()
    assert frames == [ref.Frame(0x81, 0, 0, b'\x01')], frames

def online():
    lib.test_link(1)
    events = drain()
    assert any(f.opcode == 0x81 and f.payload[0] == 2 and len(f.payload) == 28 for f in events)

def open_tcp(pull=True):
    global seq
    seq = seq % 255 + 1
    frame = ref.Frame(0x30, seq, 0, b'\x04test\x50\x00' + bytes([3 if pull else 1]))
    assert feed(frame.encode()) == []
    lib.test_connect()
    acks = drain()
    assert acks == [ref.Frame(0x80, seq, 0, b'\x00\x01\xc0\x00\x02\x14\x00\xc0')], acks
    return 1

boot()
hello = command(1)
assert hello == b'\x01\x00\x00\x02\x08\x02\x7f\x00\x00\x00PerryNet Pico W\x00'
assert command(0x70, bytes(range(256)), fragment=True) == bytes(range(256))
assert command(0x70, b'\xc0\xdb' * 255 + b'\xff') == b'\xc0\xdb' * 255 + b'\xff'
command(0x70, bytes(512), status=3)
command(0x7f, status=2)
# CRC, version, length, malformed escapes, oversize and deterministic resync.
bad = ref.Frame(0x70, 44, 2, b'x').body_without_crc() + b'\x00\x00'
assert feed(ref.slip_encode(bad))[0].payload == b'\x01'
assert feed(ref.Frame(0x70, 45, 2, b'x', version=2).encode())[0].payload == b'\x01'
assert feed(b'\xc0\x01\xdb\x11garbage\xc0')[0].payload == b'\x01'
assert feed(b'\xc0'+b'x'*600+b'\xc0')[0].payload == b'\x03'
assert command(0x70, b'recovered') == b'recovered'
rng = random.Random(1979)
for _ in range(100):
    payload = rng.randbytes(rng.randrange(512))
    assert command(0x70, payload, fragment=bool(rng.randrange(2))) == payload
# Partial request/queued reply discarded on both routes, including rapid epochs.
lib.test_feed(b'\xc0\x01\x70', 3); lib.test_mode(0); assert raw() == b''
lib.test_mode(1); assert drain() == [ref.Frame(0x81, 0, 0, b'\x01')]
assert command(0x70, b'new session') == b'new session'
# Never consume a request or truncate its response when output is full.
lib.test_fill_output(); wire=ref.Frame(0x70, 201, 0, b'blocked').encode()
lib.test_feed(wire, len(wire)); assert raw() == b'\xaa'*4096
frames=poll(); assert frames == [ref.Frame(0x80, 201, 0, b'\0blocked')]
# RAM credentials, errors, explicit persistence, no plaintext password readback.
command(0x11, b'\x03\x08AP1password')
assert command(0x10) == b'\x03\x01AP1'
command(0x11, b'\x03\x00A\0B', status=11)
command(0x11, b'\x21\x00'+b'x'*33, status=3)
command(0x15)
command(0x11, b'\x03\x00AP2')
lib.test_torn(30); command(0x15, status=8)
boot(); assert command(0x10) == b'\x03\x01AP1'
for _ in range(16): command(0x15)
command(0x15, status=10)
boot(); command(0x15)
# New startup settings survive legacy PerryNet save commands. Auto-connect is
# independent of the CPC route; an explicit JOIN works with auto-connect off.
assert lib.test_set_startup(9600,1,0)==0
command(0x15)
joins=lib.test_join_count();lib.test_boot()
assert lib.test_join_count()==joins
assert [lib.test_startup(i) for i in range(3)]==[9600,1,0]
lib.test_mode(1);drain();command(0x12)
assert lib.test_join_count()==joins+1
lib.test_boot_wifi()
assert drain()==[ref.Frame(0x81,0,0,b'\x01')]
assert command(0x70,b'boot wifi')==b'boot wifi'
assert lib.test_set_startup(115200,0,1)==0
joins=lib.test_join_count();boot()
assert lib.test_join_count()==joins+1
# Logical baud fallback, confirmation and RTS/CTS rejection.
command(0x51, (19200).to_bytes(4,'little')+b'\x01', status=9)
command(0x51, (19200).to_bytes(4,'little')+b'\x00')
poll(100); poll(5100); assert command(0x50) == (9600).to_bytes(4,'little')+b'\x00'
command(0x51, (57600).to_bytes(4,'little')+b'\x00'); poll(100)
command(0x70, b'confirm'); poll(6000)
assert command(0x50) == (57600).to_bytes(4,'little')+b'\x00'
command(0x20, b'test', status=6)
command(0x12); online()
assert len(command(0x14)) == 28 and len(command(0x16)) == 77
assert command(0x20, b'test') == bytes([192,0,2,10])
# Delayed DNS, BUSY, failure, timeout and late callback after mode reset.
lib.test_dns_defer(1)
assert feed(ref.Frame(0x20, 202, 0, b'test').encode()) == []
command(0x20, b'test', status=10)
lib.test_dns_reply(0); assert drain() == [ref.Frame(0x80,202,0,b'\x07')]
assert feed(ref.Frame(0x20,203,0,b'test').encode()) == []
assert poll(15001) == [ref.Frame(0x80,203,0,b'\x07')]
lib.test_dns_reply(1); assert drain() == []
assert feed(ref.Frame(0x20,204,0,b'test').encode()) == []
lib.test_mode(0);lib.test_mode(1);drain();lib.test_dns_reply(1);assert drain()==[]
lib.test_dns_defer(0)
# Pull TCP buffers retain data through FIN; receive window waits for host consumption.
ch=open_tcp()
data=bytes(range(256))*8
assert lib.test_tcp_rx(data,len(data)) == 0
assert lib.test_tcp_rx(b'x',1) != 0
assert lib.test_credit() == 0
lib.test_tcp_fin(); assert drain() == []
got=bytearray()
while len(got)<len(data): got.extend(command(0x35, b'\xff\x01',ch))
assert got==data and lib.test_credit()==len(data)
# CLOSED may have been emitted in the final command's subsequent poll.
command(0x35, channel=ch, status=4)
# Async TCP data throttle and output pressure; reset/error events.
ch=open_tcp(False)
assert lib.test_tcp_rx(b'a'*64,64)==0
lib.test_fill_output(); lib.test_poll(120); assert raw()==b'\xaa'*4096
assert poll() == [ref.Frame(0x82,0,ch,b'a'*32)]
assert poll(119) == []
assert poll(1) == [ref.Frame(0x82,0,ch,b'a'*32)]
assert command(0x32,b'outgoing',ch)==b'\x08\x00'
lib.test_tcp_error(); events=drain()+poll()
assert any(f.payload==b'\x12\x08' for f in events) and any(f.payload==b'\x11' for f in events)
# Listeners, accepts and accepted peers use the same channel contract.
assert command(0x33,b'\x34\x12')==b'\x80\x34\x12'
lib.test_accept();events=drain()
assert events == [ref.Frame(0x81,0,1,b'\x10\x80\xc0\x00\x02\x0b\xd2\x04')]
command(0x31,channel=1); command(0x34,channel=0x80)
# UDP source metadata, payload cap, overflow event, eight channels/no ninth slot.
for ch in range(1,9): assert command(0x40,b'\x00\x00') == bytes([ch])+b'\x50\xc3'
command(0x40,b'\0\0',status=5)
packet=bytes(range(256))+b'truncated'
lib.test_udp_rx(packet,len(packet));lib.test_udp_rx(b'drop',4)
frames=poll()+poll()
assert ref.Frame(0x81,0,8,b'\x20\x08') in frames
assert ref.Frame(0x83,0,8,b'\xc0\x00\x02\x0c\xe1\x10'+packet[:256]) in frames
assert command(0x42,b'\xc0\x00\x02\x0c\xe1\x10hello',8)==b'\x05\x00'
command(0x42,b'\0'*6,8,status=11)
for ch in range(1,9): command(0x41,channel=ch)
assert command(0x60)[0] == 0 # no fabricated UTC before time synchronization
lib.test_ntp_enable(); poll(60001); lib.test_ntp_reply(0)
assert command(0x60)[0] == 0
lib.test_ntp_reply(1); poll(2000)
clock=command(0x60); assert clock[0] == 1 and int.from_bytes(clock[1:5], 'little') == 1800000002
# UTC survives the 32-bit uptime wrap while the poll loop maintains its anchor.
poll(0xffff0000); poll(100000)
assert int.from_bytes(command(0x60)[1:5], 'little') == 1800000002 + (0xffff0000+100000)//1000
command(0x13); command(0x33,b'\x50\x00',status=6)
command(2)
assert command(0x10)==b'\x03\x01AP1'
assert command(0x50)==(9600).to_bytes(4,'little')+b'\0'
lib.test_mode(0)
print(f'PerryNet: PASS ({checks} command assertions; reference framing, routes, persistence, DNS/TCP/UDP callbacks, backpressure)')
# Exercise the user-facing USB adapter against the same production engine.
spec=importlib.util.spec_from_file_location('usb_helper',root/'tools/perrynet_usb.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
class Console:
    def __init__(self):self.lines=[]
    def write(self,data):
        line=data.decode('ascii').strip()
        if line.startswith('mode '):
            wifi=line=='mode wifi';lib.test_mode(wifi)
            answer='Mode: wifi (PerryNet v1)' if wifi else 'Mode: rs232 (DB9)'
        elif line.startswith('tx '):
            wire=bytes.fromhex(line[3:]);lib.test_feed(wire,len(wire))
            for _ in range(5):lib.test_poll(0)
            answer=f'Queued {len(wire)} bytes'
        elif line=='rx':
            b=C.create_string_buffer(128);n=lib.test_read(b,128)
            answer=b.raw[:n].hex(' ').upper() if n else 'RX empty'
        else:raise AssertionError(line)
        self.lines.extend([b'WIFI ip=192.0.2.20\r\n',(answer+'\r\n').encode('ascii')])
    def flush(self):pass
    def readline(self):return self.lines.pop(0) if self.lines else b''
lib.test_boot();client=helper.Client(Console());client.select('wifi')
assert client.request(1)[10:]==b'PerryNet Pico W\0'
for payload in (bytes(range(256)),b'x'*119+b'\xc0\xdb'*190):
    assert client.request(0x70,payload)==payload
assert not client.status()['connected']
lib.test_link(1);assert client.status()['ip']=='0.0.0.0' # harness netif is deliberately unset
assert client.request(0x20,b'test')==bytes([192,0,2,10])
client.select('rs232')
print('USB helper: PASS (text command adapter, unsolicited Wi-Fi lines, fragmented binary frames, ACK/CRC, selection)')
lib.test_tcp_serial()
print('TCP/RS232: PASS (custom port, binary duplex, TCP credit, stalled writes, exclusive client, FIN, reconnects and Wi-Fi loss)')
