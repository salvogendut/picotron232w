#!/usr/bin/env python3
"""Build pico4ewenterm with RASM and package three files on a CPC DATA disk."""
from pathlib import Path
import os
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent

def disk(files, output):
    data=bytearray(b'\xe5'*(40*4608))
    slot, block=0,2
    for p in files:
        blob=p.read_bytes()
        name,ext=p.name.split('.')
        for extent,start in enumerate(range(0,len(blob),16384)):
            part=blob[start:start+16384]
            records=(len(part)+127)//128
            count=(records+7)//8
            entry=bytearray(32)
            entry[1:12]=(name.ljust(8)+ext.ljust(3)).encode('ascii')
            entry[12]=extent&31;entry[14]=extent>>5;entry[15]=records
            entry[16:16+count]=bytes(range(block,block+count))
            data[slot*32:(slot+1)*32]=entry
            data[block*1024:block*1024+records*128]=part.ljust(records*128,b'\x1a')
            block+=count;slot+=1
    header=bytearray(256)
    header[:34]=b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n'
    header[34:48]=b'PICO4EWEN'.ljust(14)
    header[48:50]=bytes([40,1]);struct.pack_into('<H',header,50,4864)
    result=bytearray(header)
    for track in range(40):
        th=bytearray(256);th[:12]=b'Track-Info\r\n';th[16]=track
        th[20:24]=bytes([2,9,0x4e,0xe5])
        for s in range(9):th[24+8*s:28+8*s]=bytes([track,0,0xc1+s,2])
        result+=th+data[4608*track:4608*(track+1)]
    output.write_bytes(result)

def main():
    dest=ROOT/'dist';dest.mkdir(exist_ok=True)
    (ROOT/'review').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pico4-build-') as td:
        subprocess.run([os.environ.get('RASM','rasm'),str(ROOT/'src/pico4.s'),'-s','-sa','-o',td+'/pico4'],cwd=dest,check=True)
        (ROOT/'review/symbols.txt').write_bytes(Path(td+'/pico4.sym').read_bytes())
        subprocess.run([os.environ.get('RASM','rasm'),str(ROOT/'src/charset.s'),'-o',td+'/font'],cwd=dest,check=True)
    for name,address in [('PICO4EWN.BIN',0x7000),('CHARSET.BIN',0x6800)]:
        b=(dest/name).read_bytes()
        assert len(b)>=128 and sum(b[:67])==int.from_bytes(b[67:69],'little')
        assert int.from_bytes(b[21:23],'little')==address
        assert int.from_bytes(b[64:67],'little')==len(b)-128
        assert address+len(b)-128 <= (0xa600 if address==0x7000 else 0x7000)
    basic=(dest/'PICO4EWN.BAS').read_bytes()
    assert basic.endswith(b'\x1a') and b'\n' not in basic.replace(b'\r\n',b'')
    basic.decode('ascii')
    files=[dest/name for name in ['PICO4EWN.BAS','PICO4EWN.BIN','CHARSET.BIN']]
    disk(files,dest/'PICO4EWN.DSK')
    print('AMSDOS checksums, load addresses, memory bounds and ASCII BASIC: PASS')

if __name__=='__main__':main()
