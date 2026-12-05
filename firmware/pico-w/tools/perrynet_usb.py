#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use PerryNet through the Revision D 0.4+ USB text console.
Close Minicom and stop CPC programs using the adapter first: selecting a mode
clears stream queues and closes sockets. Never arms the CPC or flashes firmware.
Wi-Fi is left selected, except for the explicit rs232 command.
Requires Python 3 and pyserial. Passwords are prompted without echo or logging.
"""
import argparse
import getpass
import importlib.util
import json
from pathlib import Path
import re
import struct
import sys
import time

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('perrynet_reference',root/'compat/perrynet/reference.py')
ref=importlib.util.module_from_spec(spec);sys.modules[spec.name]=ref;spec.loader.exec_module(ref)
ERRORS=['OK','BAD_FRAME','BAD_OPCODE','BAD_LENGTH','BAD_CHANNEL','NO_SLOT','WIFI_DOWN',
        'CONNECT_FAILED','IO_ERROR','UNSUPPORTED','BUSY','BAD_ARGUMENT']

class Client:
    def __init__(self,port):
        self.port=port;self.seq=0;self.buffer=bytearray();self.frames=[]
    def console(self,line,accept):
        self.port.write(line.encode('ascii')+b'\r');self.port.flush()
        until=time.monotonic()+5
        while time.monotonic()<until:
            text=self.port.readline().decode('ascii',errors='replace').strip()
            if accept(text):return text
            if text and not text.startswith(('WIFI ', 'CPC Revision D')):
                raise RuntimeError('Unexpected USB response: '+text)
        raise TimeoutError('USB console timeout')
    def select(self,mode):
        self.console('mode '+mode,lambda s:s.startswith('Mode: '+mode))
        self.buffer.clear();self.frames.clear()
    def poll(self):
        text=self.console('rx',lambda s:s=='RX empty' or re.fullmatch(r'(?:[0-9A-F]{2} ?)+',s))
        if text=='RX empty':return
        self.buffer.extend(bytes.fromhex(text))
        while 0xc0 in self.buffer:
            at=self.buffer.index(0xc0);body=bytes(self.buffer[:at]);del self.buffer[:at+1]
            if body:
                for decoded in ref.slip_feed([b'\xc0'+body+b'\xc0']):
                    frame=ref.decode_body(decoded)
                    if frame.version!=1:raise RuntimeError('Unexpected protocol version')
                    self.frames.append(frame)
        if len(self.buffer)>1040:raise RuntimeError('Oversize/incomplete SLIP frame')
    def request(self,op,payload=b'',channel=0,timeout=20):
        self.seq=self.seq%255+1
        wire=ref.Frame(op,self.seq,channel,payload).encode()
        for at in range(0,len(wire),48):
            data=wire[at:at+48]
            self.console('tx '+data.hex(' ').upper(),lambda s:s==f'Queued {len(data)} bytes')
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            self.poll()
            for i,f in enumerate(self.frames):
                if f.opcode==0x80 and f.seq==self.seq and f.channel==channel:
                    del self.frames[i]
                    if not f.payload:raise RuntimeError('Empty ACK')
                    if f.payload[0]:
                        code=f.payload[0];raise RuntimeError(ERRORS[code] if code<len(ERRORS) else f'Error {code}')
                    return f.payload[1:]
            time.sleep(.01)
        raise TimeoutError('PerryNet ACK timeout')
    def status(self):
        b=self.request(0x14)
        if len(b)!=28:raise RuntimeError('Bad WIFI_STATUS length')
        ip=lambda x:'.'.join(map(str,x))
        return dict(status=b[0],connected=bool(b[1]),rssi=struct.unpack_from('<i',b,2)[0],
                    ip=ip(b[6:10]),gateway=ip(b[10:14]),mask=ip(b[14:18]),dns=ip(b[18:22]),mac=b[22:28].hex(':'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',default='/dev/ttyACM0')
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('probe','status','connect','disconnect','time','rs232'):sub.add_parser(name)
    cfg=sub.add_parser('configure');cfg.add_argument('--ssid',required=True)
    cfg.add_argument('--open',action='store_true');cfg.add_argument('--save',action='store_true')
    dns=sub.add_parser('dns');dns.add_argument('host')
    echo=sub.add_parser('tcp-echo');echo.add_argument('host');echo.add_argument('tcp_port',type=int)
    echo.add_argument('--text',default='PerryNet Pico W loopback\r\n')
    args=p.parse_args()
    import serial
    with serial.Serial(args.port,115200,timeout=.1,write_timeout=2,exclusive=True,
                       rtscts=False,xonxoff=False,dsrdtr=False) as port:
        port.write(b'\x08'*256+b'\r');port.flush();time.sleep(.15);port.reset_input_buffer()
        client=Client(port);client.select('rs232' if args.command=='rs232' else 'wifi')
        if args.command=='rs232':print('RS232 selected');return
        if args.command=='probe':
            hello=client.request(1)
            if len(hello)<11:raise RuntimeError('Short HELLO')
            print('Firmware:',hello[10:].rstrip(b'\0').decode('ascii',errors='replace'))
            print('Version: %d.%d; max payload: %d; channels: %d; listeners: %d'%
                  (hello[0],hello[1],int.from_bytes(hello[2:4],'little'),hello[4],hello[5]))
            data=bytes(range(256))
            if client.request(0x70,data)!=data:raise RuntimeError('Binary PING mismatch')
            print('PASS: all 256 byte values via PerryNet PING')
        elif args.command=='configure':
            ssid=args.ssid.encode('utf8');password=b'' if args.open else getpass.getpass('Wi-Fi password: ').encode('utf8')
            if not 1<=len(ssid)<=32 or (not args.open and not 8<=len(password)<=63):
                raise ValueError('SSID must be 1-32 bytes; WPA2 password 8-63 bytes')
            client.request(0x11,bytes([len(ssid),len(password)])+ssid+password)
            if args.save:client.request(0x15)
            print('Settings saved to flash' if args.save else 'Settings changed in RAM')
            client.request(0x12)
        elif args.command=='connect':client.request(0x12)
        elif args.command=='disconnect':client.request(0x13)
        elif args.command=='dns':print('.'.join(map(str,client.request(0x20,args.host.encode('ascii')))))
        elif args.command=='time':
            b=client.request(0x60);print(json.dumps(dict(valid=bool(b[0]),unix_utc=int.from_bytes(b[1:5],'little'),uptime_ms=int.from_bytes(b[5:9],'little'))))
        elif args.command=='tcp-echo':
            host=args.host.encode('ascii');data=args.text.encode('utf8')
            if not 1<=len(host)<=253 or not 1<=args.tcp_port<=65535 or len(data)>512:
                raise ValueError('Invalid host, port or text length (max 512 bytes)')
            b=client.request(0x30,bytes([len(host)])+host+struct.pack('<HB',args.tcp_port,3));channel=b[0]
            try:
                sent=client.request(0x32,data,channel)
                if int.from_bytes(sent,'little')!=len(data):raise RuntimeError('Partial TCP send')
                got=bytearray();until=time.monotonic()+20
                while len(got)<len(data) and time.monotonic()<until:
                    got.extend(client.request(0x35,struct.pack('<H',min(511,len(data)-len(got))),channel));time.sleep(.02)
                if got!=data:raise RuntimeError('TCP echo mismatch/timeout')
                print(f'PASS: {len(data)} TCP echo bytes')
            finally:client.request(0x31,channel=channel)
        if args.command in ('configure','connect'):
            until=time.monotonic()+35
            while time.monotonic()<until:
                status=client.status()
                if status['connected']:break
                time.sleep(.25)
            else:raise TimeoutError('Wi-Fi association/DHCP did not complete')
        print(json.dumps(client.status(),indent=2))

if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,TimeoutError,OSError) as e:raise SystemExit(str(e))
