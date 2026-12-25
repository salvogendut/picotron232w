#!/usr/bin/env python3
"""Build and test the PICOTRON/232/W C128 cartridge firmware for all four boards.

Checks the pinned Pico SDK and Arm toolchain, runs the host tests, builds
pico, pico_w, pico2 and pico2_w, runs the PIO model on the assembled bus
programs and checks each image. --publish copies the UF2 files to dist/.

Environment: PICO_SDK_PATH, PICO_TOOLCHAIN_PATH, optionally CMAKE, CC_HOST,
picotool_DIR and pioasm_DIR (prebuilt host tools, when no C++ compiler is
installed).
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SDK_COMMIT = 'a1438dff1d38bd9c65dbd693f0e5db4b9ae91779'
SUBMODULES = {'tinyusb': '86ad6e56c1700e85f1c5678607a762cfe3aa2f47',
              'lwip': '77dcd25a72509eb83f72b033d219b1d40cd8eb95',
              'cyw43-driver': 'dd7568229f3bf7a37737b9e1ef250c26efe75b23'}
BOARDS = ('pico', 'pico_w', 'pico2', 'pico2_w')
MIN_FREE_RAM = 8192


def run(args, **kwargs):
    print('+', ' '.join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True, **kwargs)


def check_pins(sdk, arm_bin):
    for directory, revision in [(sdk, SDK_COMMIT)] + [(sdk/'lib'/k, v) for k, v in SUBMODULES.items()]:
        actual = subprocess.check_output(['git', '-C', str(directory), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != revision:
            raise SystemExit(f'Expected {directory} at {revision}, got {actual}')
        if subprocess.check_output(['git', '-C', str(directory), 'status', '--porcelain', '--untracked-files=no']):
            raise SystemExit(f'{directory} has local changes')
    version = subprocess.check_output([str(arm_bin/'arm-none-eabi-gcc'), '-dumpfullversion'], text=True).strip()
    if version != '14.3.1':
        raise SystemExit(f'Published build requires Arm GNU 14.3.Rel1 (GCC 14.3.1), found {version}')


def host_tests(out):
    cc = os.environ.get('CC_HOST', 'cc')
    flags = ['-std=c11', '-O1', '-g', '-Wall', '-Wextra', '-Werror', '-I'+str(ROOT/'src'), '-I'+str(ROOT/'tests')]
    tests = {
        'test_acia': ['src/acia.c', 'tests/test_acia.c'],
        'test_modem': ['src/modem.c', 'src/store.c', 'tests/net_fake.c', 'tests/flash_fake.c', 'tests/test_modem.c'],
        'test_store': ['src/store.c', 'tests/flash_fake.c', 'tests/test_store.c'],
    }
    for name, sources in tests.items():
        run([cc, *flags, *[ROOT/s for s in sources], '-o', out/name])
        run([out/name])


def check_image(build, board, nm):
    elf = build/f'picotron232w_c128_{board}.elf'
    symbols = {}
    for line in subprocess.check_output([str(nm), str(elf)], text=True).splitlines():
        parts = line.split()
        if len(parts) == 3:
            symbols[parts[2]] = int(parts[0], 16)
    free = symbols['__HeapLimit'] - symbols['end']
    if free < MIN_FREE_RAM:
        raise SystemExit(f'{board}: only {free} bytes of RAM left, need {MIN_FREE_RAM}')
    wifi = 'cyw43_arch_init' in symbols
    if wifi != board.endswith('_w'):
        raise SystemExit(f'{board}: Wi-Fi code {"present" if wifi else "missing"}')
    if 'modem_poll' in symbols and not wifi:
        raise SystemExit(f'{board}: the Wi-Fi modem must not be built without Wi-Fi')
    # Core 1 and the flash writers must run from RAM (copy_to_ram).
    for name in ('core1_main', 'acia_tick', 'acia_write', 'store_program', 'store_erase', 'flash_range_erase'):
        if name in symbols and not 0x20000000 <= symbols[name] < 0x20082000:
            raise SystemExit(f'{board}: {name} is not in RAM')
    uf2 = build/f'picotron232w_c128_{board}.uf2'
    if not uf2.is_file() or uf2.stat().st_size % 512:
        raise SystemExit(f'{board}: bad UF2')
    print(f'{board}: {free} bytes of RAM free, Wi-Fi {"on" if wifi else "off"}, {uf2.stat().st_size} byte UF2')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--board', choices=BOARDS, action='append', help='build only these (default: all four)')
    parser.add_argument('--build-dir', type=Path, default=ROOT/'build')
    parser.add_argument('--publish', action='store_true', help='copy the checked UF2 files to dist/')
    args = parser.parse_args()
    boards = args.board or list(BOARDS)
    if args.publish and boards != list(BOARDS):
        raise SystemExit('--publish builds all four boards')
    sdk = Path(os.environ['PICO_SDK_PATH']).resolve()
    arm_bin = Path(os.environ['PICO_TOOLCHAIN_PATH']).resolve()/'bin'
    check_pins(sdk, arm_bin)
    out = args.build_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    host_tests(out)
    cmake = os.environ.get('CMAKE', 'cmake')
    for board in boards:
        build = out/board
        run([cmake, '-S', ROOT, '-B', build, '-G', 'Unix Makefiles', '-DCMAKE_BUILD_TYPE=Release', f'-DPICO_BOARD={board}'])
        run([cmake, '--build', build, '-j', str(min(os.cpu_count() or 2, 8))])
        check_image(build, board, arm_bin/'arm-none-eabi-nm')
    run([sys.executable, ROOT/'tests/test_pio.py', out/boards[0]/'c128_bus.pio.h'])
    if args.publish:
        dist = ROOT/'dist'
        dist.mkdir(exist_ok=True)
        for board in BOARDS:
            shutil.copy2(out/board/f'picotron232w_c128_{board}.uf2', dist)
        files = sorted(p for p in ROOT.rglob('*') if p.is_file() and p.name != 'SHA256SUMS'
                       and not p.is_relative_to(out) and not p.is_relative_to(ROOT/'build')
                       and '__pycache__' not in p.parts and p.suffix != '.pyc')
        (ROOT/'SHA256SUMS').write_text(''.join(
            f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}\n' for p in files))
        print('Published the four UF2 files and SHA256SUMS')


if __name__ == '__main__':
    main()
