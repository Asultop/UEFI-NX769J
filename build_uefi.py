#!/usr/bin/env python3
"""Build and inspect the NX769J power-on firmware with UniXNU."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parent
PKG = ROOT / 'Platforms/ZTE/nx769jPkg'
MENU = ROOT / 'Binaries/nx769j/Nx769jPowerOnMenu.efi'


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def inputs(device):
    count = 0
    for line in (device / 'proprietary-files.txt').read_text().splitlines():
        if not line.startswith(('Binaries/nx769j/QcomPkg/Drivers/', 'Resources/DTBs/nx769j.dtb ')):
            continue
        path, _, digest, _ = map(str.strip, line.split('|'))
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise SystemExit(f'Firmware input mismatch: {path}')
        count += 1
    if count != 53:
        raise SystemExit(f'Expected 52 DXE drivers and one DTB, got {count} inputs')
    print('Verified 53 firmware input hashes', flush=True)
    run(sys.executable, device / 'scripts/check-memory-map.py',
        '--dtb', ROOT / 'Resources/DTBs/nx769j.dtb',
        '--map', PKG / 'Library/MemoryMapLib/MemoryMapLib.c')
    with tempfile.TemporaryDirectory() as tmp:
        test = Path(tmp) / 'keys'
        run('clang', '-Wall', '-Werror', PKG / 'Drivers/Nx769jKeysDxe/Test/keys_host.c', '-o', test)
        run(test)


def inspect(core, device, fd):
    sys.path.insert(0, str(core / 'scripts'))
    from unixnu import boot_template as bt
    checks = runpy.run_path(str(device / 'firmware/menu/integrate-fd.py'))
    data = fd.read_bytes()
    if len(data) != checks['FD_BYTES']:
        raise SystemExit('Wrong FD size')
    nested = bt.fv_files(bt.compressed_volume(data)[4], 8)[2]
    if len(bt.fv_files(data)[2]) != 2 or len(nested) != 43:
        raise SystemExit('Unexpected in-place base FV inventory')
    checks['validate_pe'](bt.loader_pe(data, '75ca63ad-fbae-4a06-92a0-f937c671251d'))
    menu = bt.loader_pe(data, checks['MENU_GUID'])
    checks['validate_pe'](menu)
    if menu != MENU.read_bytes():
        raise SystemExit('Embedded menu differs from the built application')
    for guid in (checks['LOADER_GUID'], '93f88daa-071f-4996-81ae-a80862ba214d',
                 '4464f9ef-0300-5ec2-81ca-741140213fd8', 'd63eb96b-aa98-4908-b913-498820499504'):
        checks['validate_pe'](bt.loader_pe(data, guid))
    print(hashlib.sha256(data).hexdigest(), fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('core', 'device', 'edk2', 'out', 'clang-bin'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    core, device, edk2, out, clang = (p.resolve() for p in
        (args.core, args.device, args.edk2, args.out, args.clang_bin))
    inputs(device)
    if not args.verify_only:
        cfg = tomllib.loads((ROOT / 'Resources/Configs/nx769j.toml').read_text())
        if cfg['uefi_fd'] != dict(base=0xa8001000, size=0x300000):
            raise SystemExit('Unexpected NX769J in-place FD geometry')
        run('bash', device / 'firmware/menu/build-selector.sh', '--power-on', core, MENU.parent,
            env=dict(os.environ, UNIXNU_EDK2=str(edk2), CLANG_BIN=str(clang) + '/'))
        run(core / 'unixnu', 'build', 'firmware', '-D', device, '--uefi', ROOT,
            '--edk2', edk2, '--out', out, '--clang-bin', clang, '--target', 'DEBUG', '-j', '12', cwd=core)
    inspect(core, device, ROOT / 'Build/nx769jPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd')


if __name__ == '__main__':
    main()
