#!/usr/bin/env python3
"""Check release links/branding/paths and verify or refresh packages and hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote
import zipfile

from sexpr import parse, node, nodes

ROOT = Path(__file__).resolve().parents[1]
CREDIT = 'PICOTRON/232/W by salvogendut 2026'
OLD = re.compile(r'usifac|ikonsgr|kiragreg|madlax|issalig|enhanced|CPC.Pico.W|revision [ABCD]|rev[-_ ]?D', re.I)


def files(folder):
    return sorted(p for p in folder.rglob('*') if p.is_file()
                  and not any(x in ('.git', '__pycache__', 'build') for x in p.relative_to(folder).parts)
                  and p.suffix not in ('.pyc', '.kicad_prl') and p.name != 'fp-info-cache')


def manifest(folder, output, write, selected=None, relative=None):
    relative = relative or folder
    selected = selected if selected is not None else files(folder)
    expected = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(relative).as_posix()}\n'
                       for p in selected if p != output)
    if write:
        output.write_text(expected)
    else:
        assert output.read_text() == expected, f'Stale manifest: {output.relative_to(ROOT)}'


def validate_links():
    failures = []
    for p in files(ROOT):
        if p.suffix != '.md':
            continue
        for target in re.findall(r'\]\(([^)]+)\)', p.read_text()):
            path = unquote(target.split('#', 1)[0])
            if not path or ':' in path:
                continue
            if not (p.parent / path).exists():
                failures.append(f'{p.relative_to(ROOT)} -> {path}')
    assert not failures, '\n'.join(failures)


def validate_design():
    hw = ROOT / 'hardware/board'
    native = [p for p in files(hw) if p.suffix.startswith('.kicad') or p.name.endswith('lib-table')]
    for p in native:
        content = p.read_text()
        assert not OLD.search(content), f'Previous branding in {p.relative_to(ROOT)}'
        for path in re.findall(r'"(\$\{KIPRJMOD\}[^\"]+)"', content):
            # KIPRJMOD is the native project directory, also for cached footprints.
            actual = Path(path.replace('${KIPRJMOD}', str(hw))).resolve()
            assert actual.is_relative_to(ROOT) and actual.exists(), (p, path)
    for suffix in ('sch', 'pcb'):
        tree = parse((hw / f'PICOTRON-232-W.kicad_{suffix}').read_text())
        title = node(tree, 'title_block')
        assert node(title, 'title')[1] == CREDIT and node(title, 'rev')[1] == '1.0'
        if suffix == 'pcb':
            assert any(t[1] == CREDIT and node(t, 'layer')[1] == 'B.SilkS'
                       for t in nodes(tree, 'gr_text'))
    for p in files(ROOT / 'fabrication/v1.0'):
        if p.suffix in ('.pdf', '.zip') or p.name == 'SHA256SUMS':
            continue
        assert not OLD.search(p.read_text()), f'Previous branding in {p.relative_to(ROOT)}'
    for name in ('erc', 'drc'):
        report = json.loads((ROOT / f'docs/hardware/review/{name}.json').read_text())
        assert not report.get('violations'), name
        assert not report.get('unconnected_items') and not report.get('schematic_parity'), name


def package(write):
    folder = ROOT / 'fabrication/v1.0'
    archive = ROOT / 'fabrication/PICOTRON-232-W-1.0.zip'
    entries = files(folder)
    if write:
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            for p in entries:
                entry = zipfile.ZipInfo(p.relative_to(folder).as_posix(), (2026, 12, 5, 0, 0, 0))
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.external_attr = 0o100644 << 16
                z.writestr(entry, p.read_bytes())
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist()) == {p.relative_to(folder).as_posix() for p in entries}
        assert z.testzip() is None
        for p in entries:
            assert z.read(p.relative_to(folder).as_posix()) == p.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='Refresh hashes and deterministic fabrication ZIP')
    args = parser.parse_args()
    validate_design()
    for name in ('bench', 'cpc'):
        assert (ROOT / f'firmware/pico-w/dist/picotron232w_{name}.uf2').is_file()
        assert (ROOT / f'firmware/pico-w/dist/pico-rs232/picotron232_pico_{name}.uf2').is_file()
    for board in ('pico', 'pico_w', 'pico2', 'pico2_w'):
        assert (ROOT / f'firmware/msx/dist/picotron232w_msx_{board}.uf2').is_file()
        assert (ROOT / f'firmware/c128/dist/picotron232w_c128_{board}.uf2').is_file()
    assert not list((ROOT / 'software').rglob('USI4EWEN.*'))
    assert not list((ROOT / 'firmware/pico-w/dist').glob('rev_d*'))
    for p in (ROOT / 'software').rglob('*.BAS'):
        data = p.read_bytes()
        data.decode('ascii')
        assert data.endswith(b'\x1a') and b'\n' not in data.replace(b'\r\n', b''), p
        assert len(p.stem) <= 8 and len(p.suffix) <= 4, p
    for p in (ROOT / 'software').rglob('*.CFG'):
        data = p.read_bytes()
        data.decode('ascii')
        assert data.endswith(b'\x1a') and b'\n' not in data.replace(b'\r\n', b''), p
    for rel in ('firmware/pico-w', 'firmware/msx', 'firmware/c128', 'software/pico4ewenterm', 'software/picoterm',
                'software/picoterm-msx', 'software/picoterm-c128', 'fabrication/v1.0'):
        folder = ROOT / rel
        manifest(folder, folder / 'SHA256SUMS', args.write)
    review = ROOT / 'docs/hardware/review/SHA256SUMS'
    selected = sorted(files(ROOT / 'hardware') + files(ROOT / 'docs/hardware') + files(ROOT / 'fabrication/v1.0'))
    manifest(ROOT, review, args.write, selected=selected, relative=ROOT)
    package(args.write)
    validate_links()
    manifest(ROOT, ROOT / 'SHA256SUMS', args.write)
    print('PASS: standalone links, branding, libraries/models, KiCad reports, CPC filenames/ASCII, fabrication ZIP and release hashes')


if __name__ == '__main__':
    main()
