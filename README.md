# UEFI-NX769J

AArch64 Mu-Silicium firmware for the nubia REDMAGIC 9 series (NX769J, SM8650). The supported configuration is the UniXNU power-on path for iOS 27.0.1 build 24A446.

[Build and verify](Building.md) · [Validation and limitations](Status.md)

| Path | Responsibility |
| --- | --- |
| [Platforms/ZTE/nx769jPkg](Platforms/ZTE/nx769jPkg) | DSC and FDF, memory map, PMIC keys, capsule policy and FAT handoff |
| [Resources/Configs/nx769j.toml](Resources/Configs/nx769j.toml) | 3 MiB FD at 0xA8001000 and boot shim settings |
| [Silicon/Qualcomm/LanaiPkg](Silicon/Qualcomm/LanaiPkg) | SM8650 platform initialization, SOC_TYPE 2 |
| [Resources/MuPatches](Resources/MuPatches) | Build-time GIC and DXE changes applied by UniXNU |
| [Resources/DevicePatches](Resources/DevicePatches) | Early CDC and map checker compatibility |
| [BootShim](BootShim) | 4 KiB arm64 entry, mailbox and optional 512 KiB correction |

The layout follows [uefi-fuxi](https://github.com/UniXNU/uefi-fuxi/tree/979056a). Shared code and six submodule pins come from [uefi-sheng](https://github.com/UniXNU/uefi-sheng/tree/e0dcc1144a02979a356271fa620bddb945475460). This snapshot keeps the Qualcomm and Silicium packages used by NX769J. See [LICENSE](LICENSE) and individual source headers for upstream notices.

The board package and configuration come from [UniXNU-NX769J](https://github.com/AsulTop/UniXNU-NX769J) revision fe015a60517716e685f5a35e7db0ae2407b5a5d5. That companion repository owns board.toml, the OS profile, menu sources, early console, kernel and image packaging. Its vendor inputs stay local. The Binaries submodule alone does not supply NX769J firmware.

## Power-on path

NX769J ABL loads the Android v4 arm64 Image at 0xA8000000. The entry publishes the UNXNFAT1 payload address through the mailbox at 0xA70FF000 and enters the 3 MiB FD at 0xA8001000. UniXNURamDiskDxe exposes the decoded FAT to the menu. DarwinBoot loads the original DPSK Frame 09 prelinked kernel. The Android action uses the appended Android Image and the live ABL device tree.

[pack-frame09.py](Resources/Scripts/pack-frame09.py) requires the exact local DPSK readback. It preserves the matching BDS, menu, DarwinBoot and 19 support files. These inputs and the OS payload are excluded from Git. The tested NX769J install method uses Qualcomm 9008 and only writes the complete boot.img to boot_a.

The generated FD is a component of the boot chain. Do not write it directly to a phone partition.
