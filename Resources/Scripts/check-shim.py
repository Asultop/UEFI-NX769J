#!/usr/bin/env python3
"""Run the NX769J shim under TCG and stop at the first FD instruction."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import tempfile


def packet(stream, request):
    payload = request.encode()
    stream.write(b'$%s#%02x' % (payload, sum(payload) & 255))
    stream.flush()
    if stream.read(2) != b'+$':
        raise RuntimeError('Unexpected GDB acknowledgement')
    reply = bytearray()
    while True:
        byte = stream.read(1)
        if not byte:
            raise EOFError('QEMU disconnected')
        if byte == b'#':
            break
        reply.extend(byte)
    if int(stream.read(2), 16) != sum(reply) & 255:
        raise RuntimeError('Invalid GDB checksum')
    stream.write(b'+')
    stream.flush()
    return bytes(reply)


def qmp(proc, command, **args):
    proc.stdin.write(json.dumps(dict(execute=command, arguments=args)) + '\n')
    proc.stdin.flush()
    while True:
        response = json.loads(proc.stdout.readline())
        if 'error' in response:
            raise RuntimeError(response)
        if 'return' in response:
            return


def check(tmp, qemu, shim, fd):
    base = 0xA7100000
    if len(fd) != 0x300000 or shim[56:60] != b'ARM\x64':
        raise ValueError('Expected a 3 MiB FD and ARM64 shim')
    (tmp / 'input.bin').write_bytes(shim + fd)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    cmd = [qemu, '-machine', 'virt', '-accel', 'tcg', '-cpu', 'max', '-m', '1792M',
           '-display', 'none', '-serial', 'none', '-monitor', 'none', '-nic', 'none',
           '-device', 'loader,file=input.bin,addr=0x48000000,cpu-num=0,force-raw=on',
           '-S', '-gdb', f'tcp:127.0.0.1:{port}', '-qmp', 'stdio']
    proc = subprocess.Popen(cmd, cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        if 'QMP' not in json.loads(proc.stdout.readline()):
            raise RuntimeError('No QMP greeting')
        qmp(proc, 'qmp_capabilities')
        with socket.create_connection(('127.0.0.1', port), timeout=15) as sock:
            with sock.makefile('rwb') as stream:
                if packet(stream, f'Z0,{base:x},4') != b'OK':
                    raise RuntimeError('Cannot set FD breakpoint')
                stop = packet(stream, 'c')
                regs = bytes.fromhex(packet(stream, 'g').decode())
                pc = int.from_bytes(regs[256:264], 'little')
                if pc != base or not stop.startswith((b'T05', b'S05')):
                    raise RuntimeError(f'Unexpected stop {stop!r} at {pc:#x}')
                qmp(proc, 'pmemsave', val=base, size=len(fd), filename='output.bin')
                if (tmp / 'output.bin').read_bytes() != fd:
                    raise RuntimeError('Relocated FD differs from input')
                print(f'PASS entry={pc:#x} bytes={len(fd)} sha256={hashlib.sha256(fd).hexdigest()}')
    finally:
        proc.kill()
        proc.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shim', type=Path)
    parser.add_argument('fd', type=Path)
    parser.add_argument('--qemu', default='qemu-system-aarch64')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        check(Path(directory), args.qemu, args.shim.read_bytes(), args.fd.read_bytes())
