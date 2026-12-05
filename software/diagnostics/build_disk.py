#!/usr/bin/env python3
"""Build and verify a CPC DATA disk with the local shared formatter."""
import importlib.util
from pathlib import Path

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('cpc_disk_format', root.parent/'common/disk_format.py')
formatter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formatter)
formatter.build(root/'DIAG.BAS', root/'DIAG.DSK')
disk = bytearray((root/'DIAG.DSK').read_bytes())
disk[34:48] = b'PICOTRON DIAG '
(root/'DIAG.DSK').write_bytes(disk)

# Validate the actual ASCII file, directory extent and disk payload.
source = (root/'DIAG.BAS').read_bytes()
assert source.endswith(b'\x1a') and b'\n' not in source.replace(b'\r\n', b'')
lines = source[:-1].decode('ascii').splitlines()
numbers = [int(line.split()[0]) for line in lines]
assert numbers == sorted(set(numbers)) and all(len(line) < 255 for line in lines)
data = b''.join(disk[512 + i*4864:512 + i*4864 + 4608] for i in range(40))
assert data[1:12] == b'DIAG    BAS' and data[2048:2048+len(source)] == source
print(f'ASCII/CRLF/EOF, {len(lines)} ordered BASIC lines, CPC DATA disk payload: PASS')
