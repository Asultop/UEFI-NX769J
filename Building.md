# Building NX769J firmware

**Companion source requirement.** The tested device revision fe015a60517716e685f5a35e7db0ae2407b5a5d5 is a local development commit. Public main at 2a265af lacks the matching menu and CDC sources. Use a local clone containing the tested revision. This repository does not publish that checkout's history.

Use Linux or WSL2 on a Linux filesystem with Python 3.11+, LLVM 18, Clang, LLD, make, a host C/C++ compiler, Git, NASM, IASL and the UniXNU build dependencies. Start with a configured [UniXNU](https://github.com/UniXNU/UniXNU) checkout and a disposable copy of the device repository. Run the commands below from this firmware repository. Adjust the sibling paths first.

~~~sh
set -e
U=$PWD
CORE=$(realpath ../UniXNU)
DEV=$(realpath ../UniXNU-NX769J)
STOCK="$DEV/.cache/firmware"
EDK="$U/Mu_Basecore"
git submodule update --init --depth 1
git -C "$EDK" submodule update --init --recursive --depth 1
make -C "$EDK/BaseTools/Source/C" -j12
~~~

Use a clean Mu_Basecore checkout. Rebuild BaseTools on the current host if the binaries were copied from another OS. Ensure the core checkout contains the menu source commit and the device OS profile.

~~~sh
git -C "$CORE" cat-file -e 0ae5817064e64896e2bdb1b73ec5bbce6d7d68ff:package
profile=ios-27.0.1-24A446
if [ ! -d "$CORE/profiles/os/$profile" ]; then
  cp -R "$DEV/os-profiles/$profile" "$CORE/profiles/os/"
fi
git -C "$DEV" submodule update --init
~~~

## DarwinBoot compatibility

For device fe015a6 and DarwinBoot e27fa7b apply this once in the disposable device checkout. The patch updates the context of Entry.S and keeps the CDC mailbox in x16 because framebuffer flushing uses x15. The core DarwinBoot checkout stays clean. Skip this step if the device already carries the fix.

~~~sh
git -C "$DEV" apply --check "$U/Resources/DevicePatches/DarwinBoot-e27fa7b.patch"
git -C "$DEV" apply "$U/Resources/DevicePatches/DarwinBoot-e27fa7b.patch"
~~~

## Local firmware inputs

Place the matching stock uefi.img and vendor_boot.img in the STOCK directory. Use a fresh output tree. The wrapper verifies the extracted DTB and all 52 driver hashes against proprietary-files.txt before compilation.

~~~sh
mkdir -p Resources/DTBs
python3 "$DEV/scripts/extract-firmware-dtb.py" --vendor-boot "$STOCK/vendor_boot.img" \
  --tree 2 -o Resources/DTBs/nx769j.dtb
python3 "$DEV/scripts/extract-uefi-drivers.py" --image "$STOCK/uefi.img" \
  --layout "$U" --dxe-inc "$U/Platforms/ZTE/nx769jPkg/Include" --require
~~~

## Compile and inspect

~~~sh
python3 build_uefi.py --core "$CORE" --device "$DEV" --edk2 "$EDK" \
  --out "$U/out" --clang-bin /usr/lib/llvm-18/bin
~~~

The wrapper builds BootShim and the power-on menu, then runs the UniXNU firmware target with board preflight enabled. Use the same command with --verify-only to repeat the host checks on an existing build. The output is Build/nx769jPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd.

The firmware config records Android boot v4. The device's generic bootimg settings override it with v0. Image assembly and the separate power-on packaging workflow remain in the device repository. This procedure stops at the FD.

## Optional QEMU relocation test

~~~sh
python3 Resources/Scripts/check-shim.py BootShim/BootShim.bin \
  Build/nx769jPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd
~~~

Use --qemu to supply the executable path. The test starts a local AArch64 virt machine under TCG, loads the combined shim and FD at 0x48000000, stops at 0xA7100000, and compares guest memory with the original FD. The breakpoint precedes the first firmware instruction. This test does not emulate SM8650 peripherals.
