#!/usr/bin/env python3
"""Build/test pinned PICOTRON/232/W firmware; --publish copies checked UF2 files to dist."""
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


def run(args, **kwargs):
    print('+', ' '.join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True, **kwargs)


def wireless_tests(build, sdk):
    wifi_test = build/'test_wifi_diag'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
         '-I'+str(ROOT/'tests/wifi_stubs'), '-I'+str(ROOT/'src'),
         ROOT/'src/wifi_diag.c', ROOT/'tests/test_wifi_diag.c', '-o', wifi_test])
    run([sys.executable, ROOT/'tests/check_wifi_diag.py', wifi_test])
    net_test = build/'test_net.so'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
         '-fPIC', '-shared', '-I'+str(ROOT/'tests/net_stubs'), '-I'+str(ROOT/'src'),
         '-I'+str(sdk/'lib/lwip/src/include'), ROOT/'src/perrynet.c', ROOT/'src/pn_net.c',
         ROOT/'src/tcp_serial.c', ROOT/'src/pn_store.c', ROOT/'tests/net_harness.c', '-o', net_test])
    run([sys.executable, ROOT/'tests/test_perrynet.py', net_test])
    # Real TCP handshakes and windows on lwIP's in-process IPv4 loopback netif.
    lwip = sdk/'lib/lwip/src'
    loop_test = build/'test_tcp_serial_lwip'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
         '-DLWIP_NETIF_LOOPBACK=1', '-DSYS_LIGHTWEIGHT_PROT=0', '-DMEM_ALIGNMENT=__SIZEOF_POINTER__',
         '-I'+str(ROOT/'tests/net_stubs'), '-I'+str(ROOT/'src'), '-I'+str(lwip/'include'),
         ROOT/'tests/test_tcp_serial_lwip.c', ROOT/'src/tcp_serial.c', *sorted((lwip/'core').glob('*.c')),
         *sorted((lwip/'core/ipv4').glob('*.c')), lwip/'netif/ethernet.c', '-o', loop_test])
    run([loop_test])


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--board', choices=('pico_w', 'pico'), default='pico_w')
    parser.add_argument('--build-dir', type=Path)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    sdk = Path(os.environ['PICO_SDK_PATH']).resolve()
    serial_only = args.board == 'pico'
    prefix = 'picotron232_pico' if serial_only else 'picotron232w'
    variant_flags = ['-DPICOTRON_RS232_ONLY=1'] if serial_only else []
    dependencies = ['tinyusb'] if serial_only else SUBMODULES
    for directory, revision in [(sdk, SDK_COMMIT)] + [(sdk/'lib'/k, SUBMODULES[k]) for k in dependencies]:
        actual = subprocess.check_output(['git', '-C', str(directory), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != revision: raise SystemExit(f'Expected {directory} at {revision}, got {actual}')
        if subprocess.check_output(['git', '-C', str(directory), 'status', '--porcelain', '--untracked-files=no']):
            raise SystemExit(f'Tracked changes in pinned dependency: {directory}')
    toolchain = Path(os.environ['PICO_TOOLCHAIN_PATH']).resolve()
    arm_bin = toolchain/'bin' if (toolchain/'bin').is_dir() else toolchain
    cc = arm_bin/'arm-none-eabi-gcc'
    if subprocess.check_output([str(cc), '-dumpfullversion'], text=True).strip() != '14.3.1':
        raise SystemExit('Published build requires Arm GNU 14.3.Rel1 (GCC 14.3.1)')
    build = (args.build_dir or (ROOT/'build'/'pico' if serial_only else ROOT/'build')).resolve(); build.mkdir(parents=True, exist_ok=True)
    cmake = os.environ.get('CMAKE', 'cmake')
    config = [cmake, '-S', ROOT, '-B', build, '-G', 'Unix Makefiles', '-DCMAKE_BUILD_TYPE=Release',
              '-DPICO_BOARD='+args.board]
    for variable, key in [('PIOASM_DIR', 'pioasm_DIR'), ('PICOTOOL_DIR', 'picotool_DIR')]:
        if variable in os.environ: config.append(f'-D{key}={os.environ[variable]}')
    run(config)
    run([cmake, '--build', build, '-j', str(min(os.cpu_count() or 2, 8))])
    test = build/'test_protocol'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
         *variant_flags, '-I'+str(ROOT/'src'), ROOT/'src/protocol.c', ROOT/'tests/test_protocol.c', '-o', test])
    run([test])
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
         *variant_flags, '-DREV_D_AUTOSTART=1', '-I'+str(ROOT/'src'), ROOT/'src/protocol.c',
         ROOT/'tests/test_protocol.c', '-o', test])
    run([test])
    safety_test = build/'test_safety'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
         '-I'+str(ROOT/'src'), ROOT/'tests/test_safety.c', '-o', safety_test])
    run([safety_test])
    if not serial_only:
        wireless_tests(build, sdk)
    setup_test = build/'test_sysinst'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
         *variant_flags, '-I'+str(ROOT/'src'), ROOT/'src/sysinst.c', ROOT/'src/pn_store.c',
         ROOT/'src/perrynet.c', ROOT/'src/protocol.c', ROOT/'tests/test_sysinst.c', '-o', setup_test])
    run([setup_test])
    bridge_test = build/'test_bridge'
    run([os.environ.get('CC_HOST', 'cc'), '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
         '-pthread', '-I'+str(ROOT/'src'), ROOT/'tests/test_bridge.c', '-o', bridge_test])
    run([bridge_test])
    run([sys.executable, ROOT/'tests/test_pio.py', build/'cpc_bus.pio.h'])
    run([sys.executable, ROOT/'tests/check_artifacts.py', build, arm_bin/'arm-none-eabi-nm', args.board])
    if args.publish:
        dist = ROOT/'dist'/'pico-rs232' if serial_only else ROOT/'dist'
        dist.mkdir(exist_ok=True)
        for variant in ('bench', 'cpc'):
            shutil.copy2(build/f'{prefix}_{variant}.uf2', dist)
        files = sorted(p for p in ROOT.rglob('*') if p.is_file() and
                       p.name != 'SHA256SUMS' and not p.is_relative_to(ROOT/'build') and not p.is_relative_to(build) and
                       '__pycache__' not in p.parts and p.suffix != '.pyc')
        (ROOT/'SHA256SUMS').write_text(''.join(
            f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}\n' for p in files))
        print('Published checked UF2s and source/artifact SHA256SUMS')


if __name__ == '__main__': main()
