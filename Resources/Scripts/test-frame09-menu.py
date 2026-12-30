"""Run GopV2's seven menu checks on the in-place FD and its decoded FAT."""
import hashlib
import json
from pathlib import Path
import sys
import struct

def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(image, report):
    from uefi_firmware import efi_compressor
    raw = image.read_bytes()
    receipt = json.loads((image.parent/'inplace.json').read_bytes())
    if sha(raw) != receipt['boot_sha256'] or report['output_sha256'] != sha(raw):
        raise ValueError('Image receipt mismatch')
    fd = raw[8192:0x302000]
    if sha(fd)!=receipt['fd'] or sha(fd)!=report['fd_sha256']:
        raise ValueError('Firmware mismatch')
    chunks = raw[0x302000:0x302000+receipt['packed']]
    if struct.unpack_from('<8sQII',chunks)!=(b'UNXNFAT1',128<<20,1<<20,128):
        raise ValueError('Bad chunk geometry')
    fat = bytearray()
    for i in range(128):
        off,n = struct.unpack_from('<II',chunks,24+i*8)
        if off+n>len(chunks) or n<8:
            raise ValueError('Bad chunk')
        block = efi_compressor.EfiDecompress(chunks[off:off+n],n)
        if len(block)!=1<<20:
            raise ValueError('Bad sector span')
        fat.extend(block)
    if sha(fat)!='c47fdb54faf98e7842e7c4061929b381cd5f4970ea1a88c01bf7d267986ad513':
        raise ValueError('Frame 09 FAT changed')
    return fd,fat


if __name__=='__main__':
    here = Path.cwd()/'scripts'
    sys.path[:0]=[str(here),str(here.parent/'tools')]
    import nx769j_prelink_revival as lineage
    report=json.loads(Path(sys.argv[sys.argv.index('--report')+1]).read_bytes())
    display=report['native_link']['archives']['libNativeLegacyDisplay.late.a']
    plugin=report['graphics']['pair']['plugin_sha256']
    if display!='e4f0f4214f7de49a48dc2fe586bc1b9aaf998089265748f4e56352a56a555253' or plugin!=lineage.RELEASES['runtime429']['plugin']:
        raise ValueError('Signed Frame 09 pair mismatch')
    if lineage.BY_PAYLOAD.setdefault((display,plugin),'runtime429')!='runtime429':
        raise ValueError('Pair mismatch')
    # Adapt just the transport reader. Keep all original payload and QEMU checks.
    fixture=here/'test_nx769j_power_menu.py'
    src=fixture.read_text()
    begin=src.index("    with image.open('rb') as stream:")
    end=src.index("    drivers = {",begin)
    src=src[:begin]+'    fd, raw = unpack(image,report)\n    recovery=True\n'+src[end:]
    if src.count('fat.write_bytes(raw[0x2b21000:end])')!=1:
        raise ValueError('Fixture has changed')
    src=src.replace('fat.write_bytes(raw[0x2b21000:end])','fat.write_bytes(raw)')
    exec(compile(src,str(fixture),'exec'),dict(__name__='__main__',__file__=str(fixture),unpack=unpack))
