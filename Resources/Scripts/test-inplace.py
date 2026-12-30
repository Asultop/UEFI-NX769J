"""Test both ABL placements and the actual Android trampoline under QEMU TCG."""
import argparse
import hashlib
import json
import runpy
import socket
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

rpc = runpy.run_path(str(Path(__file__).with_name('check-shim.py')))
packet, qmp = rpc['packet'], rpc['qmp']
BASE, FDT, SCRATCH = 0xa8000000, 0xb7390000, 0x48000000


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def run(qemu, tmp, image, dtb, shift, android, code, packed):
    # ldr x0..x4 from the literal pool, then br x4
    regs = [FDT, BASE, BASE + 0x301000 + packed, 0, SCRATCH + 4096 if android else BASE + shift]
    start = struct.pack('<6I5Q', *[0x58000000 | ((6+i)*32) | i for i in range(5)],0xd61f0080,*regs)
    (tmp/'start').write_bytes(start.ljust(4096, b'\0') + code)
    (tmp/'input').write_bytes(image)
    (tmp/'tree').write_bytes(dtb)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0))
        port = probe.getsockname()[1]
    cmd = [qemu,'-machine','virt','-accel','tcg','-cpu','max','-m','2816M','-display','none',
           '-monitor','none','-serial','none','-nic','none','-S','-gdb',f'tcp:127.0.0.1:{port}','-qmp','stdio']
    for filename, addr in [('tree', FDT),('input', BASE+shift),('start',SCRATCH)]:
        cmd.extend(['-device',f'loader,file={filename},addr={addr:#x},force-raw=on'+(',cpu-num=0' if filename=='start' else '')])
    proc = subprocess.Popen(cmd,cwd=tmp,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        check('QMP' in json.loads(proc.stdout.readline()), 'QMP')
        qmp(proc,'qmp_capabilities')
        with socket.create_connection(('127.0.0.1',port),timeout=30) as sock, sock.makefile('rwb') as s:
            stop = BASE if android else BASE+4096
            check(packet(s,f'Z0,{stop:x},4')==b'OK','breakpoint')
            cause = packet(s,'c')
            raw = bytes.fromhex(packet(s,'g').decode())
            pc = struct.unpack_from('<Q',raw,256)[0]
            check(pc==stop and cause.startswith((b'T05',b'S05')),f'PC {pc:#x} stop {cause!r}')
            check(struct.unpack_from('<Q',raw)[0]==FDT,'FDT changed')
            expected = image[-37089200:] if android else image
            qmp(proc,'pmemsave',val=BASE,size=len(expected),filename='output')
            check((tmp/'output').read_bytes()==expected,'RAM mismatch')
            if not android:
                qmp(proc,'pmemsave',val=0xa70ff000,size=48,filename='box')
                box = struct.unpack('<6Q',(tmp/'box').read_bytes())
                check(box[:3]==(0x314b44524e584e55,0xa8301000,packed) and box[3]==4 and
                      not (box[4]&5) and box[5]==zlib.crc32(image[-37089200:]), 'mailbox mismatch')
            print(f'PASS shift={shift:#x} PC={pc:#x} bytes={len(expected)} Android={android}',flush=True)
    finally:
        proc.kill()
        proc.wait()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('dtb',type=Path)
    p.add_argument('--qemu', default='qemu-system-aarch64')
    a=p.parse_args()
    report=json.loads((a.directory/'inplace.json').read_bytes())
    boot=(a.directory/'boot.img').read_bytes()
    check(hashlib.sha256(boot).hexdigest()==report['boot_sha256'],'boot hash')
    image=boot[4096:4096+struct.unpack_from('<I',boot,8)[0]]
    tramp=(a.directory/'trampoline.bin').read_bytes()
    check(image[4096:0x301000].count(tramp)==0,'unexpected uncompressed FV')
    for shift,android in [(0,False),(0x80000,False),(0,True)]:
        with tempfile.TemporaryDirectory() as tmp:
            run(a.qemu,Path(tmp),image,a.dtb.read_bytes(),shift,android,tramp,report['packed'])
