# nikon-z9-final27af-mark2-patcher

**Nikon Z9 C5.32：FINAL27_AF + Mark2 v15 自定义快门声 合并补丁工具**
Build the **FINAL27_AF + Mark2 v15** merged firmware for the **Nikon Z9 (C5.32)** locally from your own official firmware.

本仓库**只包含脚本、上游补丁数据和上游源码，不包含、不分发任何尼康固件**（没有任何 \`.bin\` 固件文件）。
This repository contains **scripts, upstream patch data and upstream source code only**. It does **not** contain or distribute any Nikon firmware image (no \`.bin\` firmware files).

---

## 中文说明

### 项目简介

把两个社区项目的成果合在一起，在官方 Z9 C5.32 固件上本地生成同一份合并固件：

- **FINAL27_AF**：来自 [monolight-33/z9-firmware-toolkit](https://github.com/monolight-33/z9-firmware-toolkit) 的真机验证版底座（AF 识别优化、Log 三档、C15/C30 RAW 预拍等）。
- **Mark2 v15**：来自 [s3lemming/z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) 的自定义快门声补丁（相机菜单中选择 SD 卡 \`CUSTOM_SOUND\` 目录里的 WAV 作为快门声）。

合并方式：以 FINAL27_AF 为底座；在原 eg（MAIN）模块范围内，把 Mark2 v15 相对官方固件改动的全部字节（31 处，共 101 字节，其中 12 处为跳转到 Mark2 代码的 B/BL 钩子）写入；再在 eg 末尾追加 Mark2 v15 的 30,574 字节尾部（自定义声音代码与数据）；更新模块长度和后续模块偏移，重算各模块 CRC16、整包 CRC16 和头部摘要，最后重新封装。

原来的合并脚本需要三份输入：官方固件、预先生成好的 FINAL27_AF 固件、预先生成好的 Mark2 v15 固件。公开版改为**只需要官方固件**：FINAL27_AF 由仓库内附带的上游 \`final27_af.patch.gz\` 现场生成；Mark2 v15 的 MAIN 模块由仓库内附带的上游 Mark2 v15 冻结源码现场编译生成（Mark2 上游本身就是“只发布源码、由用户本地从自己的原厂模块生成”的设计，尾部代码里包含从原厂模块读取的指令/资源，因此本仓库不附带任何编译后的 Mark2 字节）。

### 引用与出处 / Credits & Referenced Repositories

| 项目 | 用途 | 许可 |
|---|---|---|
| [monolight-33/z9-firmware-toolkit](https://github.com/monolight-33/z9-firmware-toolkit) | FINAL27_AF 补丁 \`patches/final27_af.patch.gz\`（取自提交 \`9b2303c\`，v1.2.0；上游 main 之后的 v2.x 已不再附带 FINAL27_AF）；\`dev/tools\` 中的 \`decrypt_firmware.py\`、\`repack_firmware.py\`、\`nikon_key.json\`、\`sig_z9.json\`、\`apply_patch.py\`（容器解包/重封装） | MIT |
| [s3lemming/z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) | Mark2 v15 自定义快门声源码（提交 \`8ddc2e07bafd5c49fb3011e55fc4e5004b70fbc6\`），完整收录于 \`vendor/z9-firmware-patch/\` | GPL-3.0-or-later |
| [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) | Mark2 项目 README 中注明的设计参考（输入身份 / 源码配方 / 独立校验输出）；本仓库未使用其代码 | 见其仓库 |

上游文件均按原样收录，许可见 \`vendor/z9-firmware-toolkit/LICENSE\` 与 \`vendor/z9-firmware-patch/LICENSE\`、\`NOTICE\`。感谢以上作者的工作。

### 输入要求

| 项目 | 值 |
|---|---|
| 文件 | 官方 Nikon Z9 固件 C5.32 \`Z_9_0532.bin\`（请自行从尼康官方渠道下载） |
| 大小 | 101,846,611 字节 |
| SHA-256 | \`2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81\` |

大小或 SHA-256 不符时脚本会直接拒绝，不会写出任何文件。

### 依赖

- Python 3.10+ 与 NumPy
- AArch64 交叉编译工具链：\`gcc-aarch64-linux-gnu\`、\`binutils-aarch64-linux-gnu\`

\`\`\`bash
sudo apt-get install python3 python3-numpy gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu
\`\`\`

Mark2 v15 的冻结字节是用 **GCC 13.3（Ubuntu 24.04）+ binutils 2.42** 生成并验证的；其他编译器版本可能生成不同字节，会被上游 Mark2 的身份校验拒绝。

### 生成与预检

\`\`\`bash
# 1. 生成合并固件（输出路径必须不存在，建议放在仓库之外）
python3 build_merged.py --official /path/to/official/Z_9_0532.bin --out ~/z9-out/Z_9_0532.bin

# 2. 刷机前静态预检
python3 precheck_merged.py --merged ~/z9-out/Z_9_0532.bin --official /path/to/official/Z_9_0532.bin
\`\`\`

预期结果：

- 输出大小 101,877,185 字节
- 输出 SHA-256 \`7084709a99d232ff5635e1a0d2c9bd9b89d9fd522f052f9e1c51d28af7ce75fe\`
- 预检最后一行 \`RESULT: PASS passed 22 fails 0\`

脚本不会修改输入文件，也不会覆盖已存在的输出；中间文件放在临时目录，结束后自动删除。

### SD 卡自定义声音文件（\`CUSTOM_SOUND/\`）

声音文件不在固件里，而是放在存储卡根目录的 \`CUSTOM_SOUND\` 文件夹中：

- RIFF WAV，PCM（格式 1）
- **48 kHz，16-bit，立体声**，小端
- 时长 **大于 0 且不超过 1.5 秒**
- 文件名（basename）为可打印 ASCII，最长 111 个字符；不递归扫描子目录，最多显示 20 个文件

不符合格式的文件会被拒绝，并保留之前已加载的声音。

### 刷机与回退

1. 若相机当前是 5.32，先用官方 5.31 固件降级到 5.31（同版本通常不会触发升级）。
2. 存储卡根目录只放生成的这一个 \`Z_9_0532.bin\`，电池电量充足，刷写过程中不要断电、不要拔卡。
3. 首次开机依次确认：能正常开机进入菜单；FINAL27_AF 的功能正常；声音菜单出现自定义声音（CUS）并能播放。
4. 出现卡死、黑屏、菜单缺失等异常时不要继续使用，刷回官方 5.31，再刷官方 5.32。

### 真机验证

合并固件（SHA-256 \`7084709a…75fe\`）已在真机 Nikon Z9 上验证：先降级到 5.31，再刷入合并后的 5.32，可正常使用。刷机前的静态预检全部通过。

### 风险与声明

- 非尼康官方项目，与 Nikon 无关联，也未获尼康认可。Nikon 和 Z 9 是尼康公司的商标。
- 修改固件有变砖风险，可能导致失去保修。请自行评估风险并自担后果，事先准备好官方固件以便回退。
- 本仓库不分发任何尼康固件；使用者需自行提供官方 \`Z_9_0532.bin\`。

---

## English

### Overview

This tool combines two community projects and builds one merged firmware locally on top of the official Nikon Z9 C5.32 firmware:

- **FINAL27_AF**, the real-camera-tested base from [monolight-33/z9-firmware-toolkit](https://github.com/monolight-33/z9-firmware-toolkit) (AF detection tuning, three Log modes, C15/C30 RAW pre-capture, etc.).
- **Mark2 v15**, the custom shutter sound patch from [s3lemming/z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) (pick a WAV from the card's \`CUSTOM_SOUND\` folder in the camera menu).

Merge method: start from FINAL27_AF; within the original eg (MAIN) module, copy every byte where Mark2 v15 differs from the official firmware (31 runs, 101 bytes, including 12 B/BL hooks into the Mark2 code); append the 30,574-byte Mark2 v15 tail; update the eg length and shift later module offsets by +30,574; recompute the module CRC16s, the package CRC16 and the header digest; re-encrypt.

The original merge script needed three firmware images (official, pre-built FINAL27_AF, pre-built Mark2 v15). This public version needs **only your official firmware**: FINAL27_AF is regenerated with the bundled upstream \`final27_af.patch.gz\`, and the Mark2 v15 MAIN module is rebuilt from the bundled upstream frozen Mark2 v15 source. (The Mark2 tail contains instructions/resources read from the user's original module, which is why Mark2 is published as source only; this repository likewise ships no compiled Mark2 bytes.)

### Credits & Referenced Repositories

| Project | Used for | License |
|---|---|---|
| [monolight-33/z9-firmware-toolkit](https://github.com/monolight-33/z9-firmware-toolkit) | FINAL27_AF patch \`patches/final27_af.patch.gz\` (from commit \`9b2303c\`, v1.2.0; later upstream v2.x releases no longer ship FINAL27_AF); \`dev/tools\` \`decrypt_firmware.py\`, \`repack_firmware.py\`, \`nikon_key.json\`, \`sig_z9.json\`, \`apply_patch.py\` (container unpack/repack) | MIT |
| [s3lemming/z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) | Mark2 v15 custom shutter sound source (commit \`8ddc2e07bafd5c49fb3011e55fc4e5004b70fbc6\`), vendored in full under \`vendor/z9-firmware-patch/\` | GPL-3.0-or-later |
| [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) | Design reference credited by the Mark2 project (input identity / source recipe / independently verified output); no code from it is used here | see that repository |

Upstream files are included unmodified; see \`vendor/z9-firmware-toolkit/LICENSE\` and \`vendor/z9-firmware-patch/LICENSE\` / \`NOTICE\`. Thanks to all upstream authors.

### Required input

| Item | Value |
|---|---|
| File | Official Nikon Z9 firmware C5.32 \`Z_9_0532.bin\` (download it yourself from Nikon) |
| Size | 101,846,611 bytes |
| SHA-256 | \`2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81\` |

If the size or SHA-256 does not match, the scripts refuse and write nothing.

### Requirements

- Python 3.10+ and NumPy
- AArch64 cross toolchain: \`gcc-aarch64-linux-gnu\`, \`binutils-aarch64-linux-gnu\`

The frozen Mark2 v15 bytes were produced and verified with **GCC 13.3 (Ubuntu 24.04) + binutils 2.42**; other compiler versions may produce different bytes and be rejected by the upstream Mark2 identity check.

### Build and static precheck

\`\`\`bash
python3 build_merged.py --official /path/to/official/Z_9_0532.bin --out ~/z9-out/Z_9_0532.bin
python3 precheck_merged.py --merged ~/z9-out/Z_9_0532.bin --official /path/to/official/Z_9_0532.bin
\`\`\`

Expected: output size 101,877,185 bytes, SHA-256 \`7084709a99d232ff5635e1a0d2c9bd9b89d9fd522f052f9e1c51d28af7ce75fe\`, and precheck ending with \`RESULT: PASS passed 22 fails 0\`.

Inputs are never modified and an existing output is never overwritten. Intermediate files are kept in a temporary directory and removed afterwards.

### SD card \`CUSTOM_SOUND/\` WAV format

RIFF WAV, PCM (format 1), **48 kHz, 16-bit, stereo**, little-endian, duration **> 0 and ≤ 1.5 s**. Basenames must be printable ASCII, at most 111 characters. No recursive scan; up to 20 files are shown.

### Flashing and rollback

1. If the camera is on 5.32, downgrade to official 5.31 first (re-flashing the same version usually does not trigger an update).
2. Put only the generated \`Z_9_0532.bin\` in the card root; keep the battery charged; do not power off or remove the card while flashing.
3. On first boot check: normal boot to menus; FINAL27_AF features work; the sound menu shows the custom sound (CUS) and plays it.
4. On any freeze, black screen or missing menu, stop using it and flash official 5.31, then official 5.32.

### Real-camera verification

The merged firmware (SHA-256 \`7084709a…75fe\`) was verified on a real Nikon Z9: downgrade to 5.31, then flash the merged 5.32; it works normally. The static pre-flash precheck passes in full.

### Disclaimer

- Not affiliated with or endorsed by Nikon. Nikon and Z 9 are trademarks of Nikon Corporation.
- Modified firmware can brick the camera and may void the warranty. Use at your own risk and keep official firmware for rollback.
- No Nikon firmware is distributed in this repository; you must supply your own official \`Z_9_0532.bin\`.

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)), because the vendored Mark2 v15 source is GPL-3.0-or-later. The vendored z9-firmware-toolkit files remain under the MIT License (\`vendor/z9-firmware-toolkit/LICENSE\`).
