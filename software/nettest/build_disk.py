#!/usr/bin/env python3
"""Build a headerless ASCII BASIC disk using the existing CPC formatter."""
import importlib.util
from pathlib import Path
root=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('formatter',root.parent/'common/disk_format.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
mod.build(root/'NETTEST.BAS',root/'NETTEST.DSK')
disk=bytearray((root/'NETTEST.DSK').read_bytes())
disk[34:48]=b'PICOTRON NET  '
disk[513:524]=b'NETTEST BAS'
(root/'NETTEST.DSK').write_bytes(disk)
source=(root/'NETTEST.BAS').read_bytes()
assert source.endswith(b'\x1a') and b'\n' not in source.replace(b'\r\n',b'')
lines=source[:-1].decode('ascii').splitlines()
nums=[int(line.split()[0]) for line in lines]
assert nums==sorted(set(nums)) and all(len(line)<255 for line in lines)
data=b''.join(disk[512+i*4864:512+i*4864+4608] for i in range(40))
assert data[1:12]==b'NETTEST BAS'
assert data[2048:2048+len(source)]==source
print(f'NETTEST: ASCII/CRLF/EOF and {len(lines)} ordered BASIC lines PASS')
