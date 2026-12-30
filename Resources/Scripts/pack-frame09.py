#!/usr/bin/env python3
"""Create the NX769J A-slot image from a verified DPSK Frame 09 readback and an in-place EDK II build."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
BOOT = '4061cb6d9bc5cf9a97c8bf39d1f21b19f9a152e1a0c3a318b882a288ad0dc707'
AVB = '78a50c8620985709f2e131cf948dcd66ecc43f09ed735e09d75751a7e21e4eb8'
MIB = 1 << 20
BIND = {'6d33944a', '1b64af87', '9b665204'}  # BDS, fileset DarwinBoot, selector
RAM = '75ca63ad-fbae-4a06-92a0-f937c671251d'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pad(data, n=4096):
    return data + bytes(-len(data) % n)


def merge(bt, built, baseline, tools, work):
    pos, outer, off, section, raw = bt.compressed_volume(built)
    head, _, rows = bt.fv_files(raw, 8)
    prev = bt.fv_files(bt.compressed_volume(baseline)[4], 8)[2]
    extras = prev[42:]
    need(len(prev) == 61 and len(rows) == 43 and off == 24 and all(f[18] == 2 for _, _, f in extras),
         'Unexpected FV or provider dispatch type')
    pinned = {g: f for _, g, f in prev if g[:8] in BIND}
    expected = [(g, pinned.get(g, f)) for _, g, f in rows] + [(g, f) for _, g, f in extras]
    need(len(dict(expected)) == 62 and set(pinned) <= dict(expected).keys() and RAM in dict(expected),
         'Missing or duplicated firmware file')
    body = bytearray(raw[:8+head])
    for guid, f in expected:
        body.extend(b'\xff' * (-len(body) % 8))
        body.extend(f)
    length = bt.align(len(body)-8, 4096)
    need(length <= 0x500000, 'FV scratch overflow')
    body.extend(b'\xff' * (8 + length - len(body)))
    struct.pack_into('<Q', body, 40, length)
    struct.pack_into('<I', body, 64, length // 4096)
    bt.put24(body, 4, length + 4)
    struct.pack_into('<H', body, 58, 0)
    struct.pack_into('<H', body, 58, -sum(struct.unpack_from(f'<{head//2}H', body, 8)) & 65535)
    (work/'expanded.bin').write_bytes(body)
    subprocess.run([tools/'LzmaCompress','-e','-o',work/'encoded.bin',work/'expanded.bin'],check=True)
    comp = (work/'encoded.bin').read_bytes()
    file = bytearray(outer[:24] + section[:24]) + comp
    bt.put24(file, 24, len(file)-24)
    bt.put24(file, 20, len(file))
    bt.file_checksum(file)
    need(len(built) == 3*MIB and pos+len(file) <= len(built), 'FD overflow')
    final = (built[:pos] + file).ljust(len(built), b'\xff')
    reread = bt.fv_files(bt.compressed_volume(final)[4], 8)[2]
    need([(g,f) for _,g,f in reread] == expected, 'FV readback failed')
    need(bt.loader_pe(final, RAM) == bt.loader_pe(built, RAM), 'Wrong RAM driver')
    return final, length, {g:sha(f) for g,f in expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ('core','edk2','source','avbtool','out'):
        parser.add_argument('--'+k, type=Path, required=True)
    parser.add_argument('--frame-report', type=Path, help='Original Frame 09 repack.json for the menu fixture')
    a = parser.parse_args()
    sys.path.insert(0, str(a.core.resolve() / 'scripts'))
    from unixnu import boot_template as bt, ramdisk
    o = a.out.resolve()
    o.mkdir(parents=True, exist_ok=False)
    src = a.source.read_bytes()
    need(sha(src) == BOOT and sha(a.avbtool.read_bytes()) == AVB, 'Unknown readback or tool')
    def avb(*args):
        subprocess.run([sys.executable, a.avbtool, *args], check=True)
    avb('verify_image','--image',a.source)
    bundle = zlib.decompress(src[4096:], 31)
    n = struct.unpack_from('<Q', bundle, 0x2800008)[0]
    android = bundle[0x2800010:0x2800050] + bundle[64:n]
    need(n == 37089200 and android[56:60] == b'ARM\x64', 'Wrong Android Image')
    fat = bundle[0x2b21000:]
    need(len(fat)==128*MIB, 'Wrong FAT')
    (o/'payload.img').write_bytes(fat)
    ramdisk.encode(o/'payload.img',o/'payload.chunks',a.edk2)
    payload = pad((o/'payload.chunks').read_bytes())
    need(40*MIB <= len(payload) <= 56*MIB, 'Unsafe Android placement')
    base = (ROOT/'Build/nx769jPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd').read_bytes()
    fd, extent, files = merge(bt,base,bundle[0x28200c0:0x2b200c0],a.edk2/'BaseTools/Source/C/bin',o)
    (o/'normal.fd').write_bytes(fd)
    driver = bt.loader_pe(fd,'d63eb96b-aa98-4908-b913-498820499504')
    mark = struct.pack('<4I',0xd5034fdf,0xd280002f,0x94000025,0xaa0103ec)
    need(driver.count(mark)==1,'Missing detached Android trampoline')
    start = driver.index(mark)
    trampoline = driver[start:start+256]
    need(struct.unpack_from('<Q',trampoline,240)[0]==n,'Android length mismatch')
    (o/'trampoline.bin').write_bytes(trampoline)
    checksum = 0x811c9dc5
    for x in fd:
        checksum = ((checksum ^ x) * 0x1000193) & 0xffffffff
    size = 4096 + len(fd) + len(payload) + n
    subprocess.run(['clang','-target','aarch64-none-elf','-c',ROOT/'BootShim/InPlace.S',
                    f'-DIMAGE_BYTES={size}',f'-DFD_CHECKSUM={checksum}',f'-DPACKED_BYTES={len(payload)}',
                    f'-DANDROID_CRC={zlib.crc32(android)}','-o',o/'shim.o'],check=True)
    rel = subprocess.check_output(['llvm-readelf','-r',o/'shim.o'],text=True)
    need('R_AARCH64_' not in rel,'Unresolved entry relocation')
    subprocess.run(['llvm-objcopy','-O','binary',o/'shim.o',o/'shim.bin'],check=True)
    shim = (o/'shim.bin').read_bytes()
    need(len(shim)==4096 and struct.unpack_from('<QQQ',shim,8)==(0,size,10), 'Invalid arm64 Image')
    header = bytearray(src[:4096])
    struct.pack_into('<I',header,8,size)
    image = o/'boot.img'
    pre = bytes(header)+pad(shim+fd+payload+android)
    need(len(pre) <= 96*MIB-65536,'boot_a overflow')
    image.write_bytes(pre)
    avb('add_hash_footer','--image',image,'--partition_name','boot','--partition_size',str(96*MIB),
        '--algorithm','NONE','--salt','5934e1c72fdf76a24cf6ebf85ba3bdfde0584e8bbd27c0e02b0eb7a4170d5110',
        '--prop','com.android.build.boot.os_version:14','--prop','com.android.build.boot.security_patch:2025-03-01',
        '--prop','com.android.build.boot.fingerprint:nubia/NX769J/NX769J:14/UKQ1.230917.001/20250331.162825:user/release-keys')
    avb('verify_image','--image',image)
    final = image.read_bytes()
    need(len(final)==96*MIB and final.startswith(pre),'Image readback failed')
    (o/'extracted.chunks').write_bytes(final[0x302000:0x302000+len(payload)])
    ramdisk.decode(o/'extracted.chunks',o/'decoded.img',a.edk2)
    need((o/'decoded.img').read_bytes()==fat,'FAT round trip')
    info=dict(source=BOOT,boot_sha256=sha(final),base_fd=sha(base),fd=sha(fd),fat=sha(fat),android=sha(android),
              packed=len(payload),header_and_image=len(pre),image_size=size,expanded_fv=extent,files=files)
    (o/'inplace.json').write_text(json.dumps(info,indent=2))
    if a.frame_report:
        report = json.loads(a.frame_report.read_bytes())
        need(report['output_sha256'] == BOOT and report['fat_sha256'] == info['fat'],
             'Frame 09 report does not describe the source payload')
        for key in ('bundle_sha256_before', 'bundle_sha256_after', 'transport_dtb_sha256',
                    'compressed_bytes', 'changed_members'):
            report.pop(key, None)
        report.update(source_sha256=BOOT, fd_sha256=info['fd'], output_sha256=info['boot_sha256'],
                      transport='UNXNFAT1', packed_bytes=len(payload), hardware_tested=False, offline_only=True)
        (o/'repack.json').write_text(json.dumps(report, indent=2))
    print({k:v for k,v in info.items() if k!='files'})


if __name__=='__main__':
    main()
