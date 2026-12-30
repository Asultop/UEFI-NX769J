# NX769J validation

Host build and BootShim relocation passed for the DEBUG CLANGPDB power-on configuration. Hardware boot remains untested for this FD.

| Input | Tested revision |
| --- | --- |
| UniXNU core | 71222d64edd2abc26488368adf49898a08c5b0ed |
| Device source | local fe015a60517716e685f5a35e7db0ae2407b5a5d5 plus [CDC compatibility patch](Resources/DevicePatches/DarwinBoot-e27fa7b.patch) |
| DarwinBoot | e27fa7b0708023282b7bc9850e2b913efe96b51c |
| Mu_Basecore | cfb93724a06ff86ff5ba971413368a7809ee42a5 |
| Host | WSL2, LLVM 18, Linux BaseTools, Windows QEMU 11.0.91 TCG |

## Observations

- The firmware package tree matches the device source tree object 7aaa16b0d5dd1da70cebf57875f570b502b9c39e.
- SHA-256 matched for 52 extracted DXE images and vendor_boot tree 2. All 37 fixed reservations were covered by the 69-descriptor map without overlap.
- The host test exercised eight PMIC key combinations, press and release, confirmation and channel error handling.
- The 3,145,728-byte FD contains two outer and 42 nested files, including 40 loadable files. The host parser found one menu and one DarwinBoot. It verified the AArch64 PE headers for those images, keys, NoCapsuleRuntimeDxe and power-on FAT.
- The embedded menu matched the newly built 117,760-byte application. EnvDxe, HALIOMMUDxe, SPMIDxe and PmicDxe matched their extracted binaries byte for byte.
- QEMU reached the FD entry at 0xA7100000 through the 192-byte shim. The full relocated FD matched the build output.

Recorded FD SHA-256: `1c741e9b46886b39f8d5b1ef467d2a8b3bcba4a77646b613ca217ea7c50d2fad`. This identifies the tested local build. Build paths, timestamps and revisions may affect subsequent outputs.

## Scope

The supported configuration enables NX769J_RAM_PROBE, NX769J_POWER_ON_MENU and NX769J_CDC_HAL. The alternate ACPI path requires additional board tables. Recovery, Android boot packaging, DXE execution on SM8650, USB, display, UFS and kernel handoff were outside this test. No device partitions were written.
