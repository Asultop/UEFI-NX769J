# NX769J validation

The in-place power-on image booted iOS 27.0.1 (24A446) on NX769J. The operator confirmed the lock screen or desktop. The host captured the logo and subsequent UBWC presentation counters. It could not decode a later screenshot.

| Input | Tested revision |
| --- | --- |
| UniXNU core | 71222d64edd2abc26488368adf49898a08c5b0ed |
| Device source | local fe015a60517716e685f5a35e7db0ae2407b5a5d5 plus [CDC compatibility patch](Resources/DevicePatches/DarwinBoot-e27fa7b.patch) |
| DarwinBoot | e27fa7b0708023282b7bc9850e2b913efe96b51c |
| Mu_Basecore | cfb93724a06ff86ff5ba971413368a7809ee42a5 |
| Host | WSL2, LLVM 18, Linux BaseTools, Windows QEMU 11.0.91 TCG |

## In-place trial 02

- Host checks covered 52 DXE inputs, DTB tree 2, 37 reservations in 72 memory descriptors and eight PMIC key combinations. The device map checker used the [map patch](Resources/DevicePatches/InPlace-map.patch).
- The 3 MiB base FD contains 43 nested files. Frame 09 packaging replaces three and adds 19 for a total of 62. The 128 MiB FAT decoded byte-for-byte from 50,245,632 bytes of UNXNFAT1 chunks.
- QEMU compared 90,484,656 bytes at the FD breakpoint for direct and +512 KiB placement. The separate Android trampoline test compared 37,089,200 bytes at the Android entry. The menu fixture passed Android, TWRP, EDL, XNU and three XNU rejection cases.
- The header and aligned Image occupy 90,488,832 bytes before the AVB footer and padding. Repacking reproduced the same 96 MiB boot.img.
- Qualcomm 9008 installation backed up the existing partitions, wrote only boot_a and verified the full readback. Primary GPT, vendor_boot_a and recovery_a matched their pre-install hashes.
- CDC confirmed XNU, journaled 16 GiB HFSX Data, both /private/var paths, NativeMetal and Goodix. There were 50 touch downs and 3,535 display latches. No panic, watchdog reset or thermal trip was recorded.
- The operator requested shutdown. GPU parking, UFS final sync and idle drain completed. QUIESCED 0x91e5b preceded a new 9008 enumeration on the same USB path.

| Artifact | SHA-256 |
| --- | --- |
| Base FD | ad6128801724a763d0d8326211dee3a02f158b350c701dc8c71692a9c4e57551 |
| Final FD | 1370319c5e7ece99a2e1d957270668db036a7bf8d4df7480c1fa2459d610a73c |
| Frame 09 FAT | c47fdb54faf98e7842e7c4061929b381cd5f4970ea1a88c01bf7d267986ad513 |
| boot_a readback | 637e371d9e35da4317240f83593777fb7d70e5101fcc8e9d630c1f8a4b601c37 |

## Scope

This trial covers a single physical XNU boot using the local Frame 09 binaries and prelinked payload. Android and TWRP have only fixture coverage. The alternate ACPI path, long-running stability and automated graphics benchmarks remain unverified.
