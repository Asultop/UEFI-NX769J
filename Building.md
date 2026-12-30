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

Apply the map checker update once and mirror the new map into the disposable device tree for board preflight.

~~~sh
git -C "$DEV" apply "$U/Resources/DevicePatches/InPlace-map.patch"
MAP=Platforms/ZTE/nx769jPkg/Library/MemoryMapLib/MemoryMapLib.c
cp "$U/$MAP" "$DEV/firmware/$MAP"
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

The wrapper builds the power-on menu, then runs the UniXNU firmware target with board preflight enabled. Use the same command with --verify-only to repeat the host checks on an existing build. The output is Build/nx769jPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd.

## Assemble the Android v4 image

Set FRAME09 to the verified local Frame 09 trial directory, AVBTOOL to the matching avbtool.py and OUT to a new output directory. The packer checks the source and tool SHA-256 pins. It builds the entry with the final FD checksum and image length. Use the matching Linux BaseTools and LLVM utilities on PATH.

~~~sh
python3 Resources/Scripts/pack-frame09.py --core "$CORE" --edk2 "$EDK" \
  --source "$FRAME09/handset/readback/boot.img" --avbtool "$AVBTOOL" \
  --frame-report "$FRAME09/candidate/repack.json" --out "$OUT"
python3 Resources/Scripts/test-inplace.py "$OUT" Resources/DTBs/nx769j.dtb \
  --qemu "$QEMU_AARCH64"
~~~

The packer verifies the AVB hash footer (algorithm NONE) and compares the decoded FAT from boot.img with the original 128 MiB payload. For the separate Windows menu fixture run from the matching GopV2 checkout with its scripts, tools and UniXNU scripts on PYTHONPATH. Supply absolute paths to the local Test.efi, QEMU directory and a fresh result directory.

~~~sh
python "$U/Resources/Scripts/test-frame09-menu.py" --boot "$OUT/boot.img" \
  --report "$OUT/repack.json" --fixture "$TEST_EFI" --qemu "$QEMU_DIR" \
  --out "$RESULTS" --gib 14 --require-posters
~~~

These checks stop at the FD and Android entries or exercise individual menu paths under QEMU. They do not emulate the SM8650. The legacy relocation test and generic device bootimg packer do not cover this layout.
