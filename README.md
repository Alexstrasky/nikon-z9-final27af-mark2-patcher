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

---

## 新增：FINAL35-lite（无 Open Gate、无 ProRes LT/Proxy）+ Mark2 v15

### 真机发现：Open Gate 补丁导致相机内无法回放视频

FINAL27_AF + Mark2 v15、纯 FINAL35 以及 FINAL35 + Mark2 v15 在 Z9 上录制的视频，在电脑上可以播放，但在相机内回放时显示「无法显示此文件」；官方 C5.32 录制的视频回放正常。

原因定位：出问题的 `.MOV` 文件的 `moov/udta` 是空的（8 字节），缺少尼康的 `NCDT` 元数据盒；官方样片的 `udta` 中有约 2.39 MB 的 `NCDT`。官方 C5.32 同样无法播放这个缺少 `NCDT` 的文件，说明问题出在录制时没有写入 `NCDT`。

真机 A/B 测试（均在 Z9 上回放）：

| 固件 | 相机内回放 |
|---|---|
| 官方 C5.32 | 正常 |
| 仅 base_v3 | 正常 |
| base_v3 + 仅冷启动复制边界提升 | 正常 |
| base_v3 + 边界提升 + log_tone + h265_prores_vft34 + prores_core + flash_fix_b3 + af_models + qdata_models | 正常 |
| base_v3 + og_slots_labels（扩展字符串池） | 正常 |
| base_v3 + 全部 7 个 Open Gate 补丁 | 无法显示此文件 |

因此问题来自 `og_slots_labels` 以外的 Open Gate 补丁：`og_dyn_hdr`、`og_slots`、`og_slots_hdr7`、`og_slots_menu`、`nraw41k32_safe`、`k41_32_delta`。这 7 个 Open Gate 补丁在 FINAL27_AF 与 FINAL35 中逐字节相同。没有继续细分到其中某一个补丁，因为上游文档说明 Z9 上的 Open Gate N-RAW 3:2 只有菜单项、实际不生效，所以整体去掉了 Open Gate。

### FINAL35-lite 的内容

- **保留**：`base_v3`、`og_slots_labels`（扩展字符串池和冷启动复制边界提升）、`log_tone`、`h265_prores_vft34` 的 H.265 五档省空间选项及菜单当前行高亮（`prores_ui_row`，按菜单键值判断，去掉两行后无需改动）、`flash_fix_b3`、`af_models`、`qdata_models`、Mark2 v15 自定义快门声。
- **去掉**：上述 6 个 Open Gate 补丁，以及未完成的 ProRes 422 LT / Proxy（视频文件类型菜单第 4、5 行，键值 `0x30CA`/`0x30CB`；菜单由 17 行变为 15 行，H.265 五档位于第 10–14 行）。
- **字符串 ID 修正**：`h265_prores_vft34` 引用的字符串 ID `3206..3212` 与 Mark2 占用的 `3206..3226` 冲突，改为 `3246..3252`，29 种语言全部重算。

真机结果：在真实 Nikon Z9 上，相机内视频回放、自定义快门声、H.265 五档菜单和当前行高亮全部正常。输出 SHA-256 `be88e306cbd4a42412b66ec1f15566f4b1a6c9a1a6ab2876f313d281b2f3e521`（101,877,185 字节）。

### 生成与校验

只需要官方 `Z_9_0532.bin`。base_v3、FINAL35-lite 中间固件由 `vendor/z9-firmware-toolkit-v2.1.0-dev/` 中的上游补丁和 feature 文件现场生成；Mark2 v15 默认由附带的上游源码编译（需要 AArch64 交叉编译器），也可以用 `--mark2` 指定自己用上游 Mark2 v15 生成的固件。

```bash
python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --out /path/outside/repo/Z_9_0532.bin
# 没有交叉编译器时：
python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --mark2 /path/mark2_v15/Z_9_0532.bin --out /path/outside/repo/Z_9_0532.bin

python3 verify_final.py --firmware /path/outside/repo/Z_9_0532.bin --official /path/Z_9_0532.bin [--mark2 /path/mark2_v15/Z_9_0532.bin]
```

预期输出 101,877,185 字节，SHA-256 `be88e306…e521`，校验以 `RESULT: PASS passed 22 fails 0` 结束。输入文件不会被修改，已存在的输出不会被覆盖。刷机与回退步骤同上文。

上游出处不变：base_v3 与 FINAL35 feature 来自 [monolight-33/z9-firmware-toolkit](https://github.com/monolight-33/z9-firmware-toolkit) v2.1.0（MIT），Mark2 v15 来自 [s3lemming/z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch)（GPL-3.0-or-later）。

---

## New: FINAL35-lite (no Open Gate, no ProRes LT/Proxy) + Mark2 v15

### Real-camera finding: the Open Gate patches break in-camera video playback

Videos recorded on the Z9 with FINAL27_AF + Mark2 v15, with pure FINAL35, or with FINAL35 + Mark2 v15 play on a computer but show 「无法显示此文件」 ("cannot display this file") during in-camera playback. Videos recorded with official C5.32 play back normally.

The affected `.MOV` files have an empty 8-byte `moov/udta` and are missing the Nikon `NCDT` metadata box, while an official recording carries about 2.39 MB of `NCDT` in `udta`. Official C5.32 also cannot play the file without `NCDT`, so the `NCDT` was never written while recording.

Real-camera A/B tests (playback checked on the Z9):

| Firmware | In-camera playback |
|---|---|
| official C5.32 | OK |
| base_v3 only | OK |
| base_v3 + cold-start copy bound lift only | OK |
| base_v3 + bound lift + log_tone + h265_prores_vft34 + prores_core + flash_fix_b3 + af_models + qdata_models | OK |
| base_v3 + og_slots_labels (extended string pool) | OK |
| base_v3 + all 7 Open Gate patches | "cannot display this file" |

The failure therefore comes from the Open Gate patches other than `og_slots_labels`: `og_dyn_hdr`, `og_slots`, `og_slots_hdr7`, `og_slots_menu`, `nraw41k32_safe`, `k41_32_delta`. All 7 Open Gate patches are byte-identical between FINAL27_AF and FINAL35. The exact single patch among those 6 was not isolated, because Open Gate was dropped as a whole: upstream documents that Open Gate N-RAW 3:2 on the Z9 only adds menu entries and does not actually work.

### What FINAL35-lite contains

- **Kept**: `base_v3`, `og_slots_labels` (extended string pool and cold-start copy bound lift), `log_tone`, the H.265 5-tier space-saving options from `h265_prores_vft34` with the current-row highlight (`prores_ui_row`, which keys on the menu item key and needed no change after removing two rows), `flash_fix_b3`, `af_models`, `qdata_models`, and the Mark2 v15 custom shutter sound.
- **Dropped**: the 6 Open Gate patches above, and the unfinished ProRes 422 LT / Proxy rows (Video file type rows 4 and 5, keys `0x30CA`/`0x30CB`; the menu goes from 17 to 15 rows, with the H.265 tiers at rows 10–14).
- **String-ID fix**: string IDs `3206..3212` referenced by `h265_prores_vft34` collided with Mark2's range `3206..3226`; they are moved to `3246..3252` and recomputed for all 29 languages.

Real-camera result: on a real Nikon Z9, in-camera video playback, the custom shutter sound, the H.265 5-tier menu and the row highlight all work. Output SHA-256 `be88e306cbd4a42412b66ec1f15566f4b1a6c9a1a6ab2876f313d281b2f3e521` (101,877,185 bytes).

### Build and verify

Only the official `Z_9_0532.bin` is required. base_v3 and the FINAL35-lite intermediate are regenerated from the upstream patch and feature files in `vendor/z9-firmware-toolkit-v2.1.0-dev/`. Mark2 v15 is rebuilt from the vendored upstream source by default (needs the AArch64 cross toolchain), or you can pass a Mark2 v15 firmware you built yourself with `--mark2`.

```bash
python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --out /path/outside/repo/Z_9_0532.bin
# without the cross toolchain:
python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --mark2 /path/mark2_v15/Z_9_0532.bin --out /path/outside/repo/Z_9_0532.bin

python3 verify_final.py --firmware /path/outside/repo/Z_9_0532.bin --official /path/Z_9_0532.bin [--mark2 /path/mark2_v15/Z_9_0532.bin]
```

Expected: 101,877,185 bytes, SHA-256 `be88e306…e521`, and the verification ending with `RESULT: PASS passed 22 fails 0`. Inputs are never modified and an existing output is never overwritten. Flashing and rollback are the same as described above.

Upstream credits are unchanged: base_v3 and the FINAL35 features come from [monolight-33/z9-firmware-toolkit](https://github.com/monolight-33/z9-firmware-toolkit) v2.1.0 (MIT); Mark2 v15 comes from [s3lemming/z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) (GPL-3.0-or-later).


## 新增：录像时长上限 v2 与长片机内回放修复 v3

在 FINAL35-lite + Mark2 v15 固件（SHA-256 `be88e306…e521`）之上，追加单段录像时长补丁。本仓库只附补丁脚本和说明，不附任何固件。

### v2：解除 125 分钟录制上限
- 原固件单段录像在 125 分钟（7,500,000 ms）停止。v1 只改了界面计时和会话停止（Layer 1，`0x40727180`），实测文件仍在 7500.493 秒停止写入。
- v2（`reclimit-360min-v2/patch_reclimit_v2.py`）同时修改三层：
  - Layer 1：界面计时与 MOVR/PRRS 会话停止，`0x40727180`，125 分钟改为 360 分钟；
  - Layer 2：MOVR/PRRS 写入器的 max_frames 上限，`0x40727364`，125m01s 改为 360m01s；
  - Layer 3：MOV 写入器动态采样表缓冲的 8 处调用点，126 分钟（19.21 MiB）改为 362 分钟（55.06 MiB）。
- 实机结果（2026-12-31）：v2 可以录制超过 125 分钟（`Z91_3382.MOV` 录到 159.36 分钟，文件结构完整），但超过约 125 分钟的文件在相机内无法回放，只能在电脑上查看；未超过 125 分钟的文件机内回放正常。

### v3：超过 125 分钟的长片可在机内回放
- 根因：机内回放 demuxer 的建表函数 `0x40cec4d0` 把音频轨和元数据轨的 chunk 数上限硬编码为 **15,750**（约 126 分钟）。`Z91_3382.MOV` 的音频轨有 19,105 个 chunk，超过上限后返回错误码 6，被拒绝回放。
- 修复（Layer 4，`reclimit-360min-v3/patch_reclimit_v3.py`）：在原有 demuxer 结构体（总大小 `0x3955f8`）内部重划视频、音频、元数据三张 chunk 表，音频/元数据上限由 15,750 提到 **45,250**（约 360 分钟），视频表相应调整为 848,197。共改 **12 条指令**（`0x40cec4d0` 建表 8 条，`0x40ce8030` 查表 4 条），不增加内存。v3 同时包含 v2 的 Layers 1+2+3。
- 实机验证（2026-12-31，Ming 确认）：刷入 v3 后，录制可以超过 125 分钟，超过 125 分钟的长片在相机内可以回放。
- 输出 SHA-256：v2 `8c0790a4b13f5ae8052bd296aee1737ce0bc292a5361409af0a47226bcf34b7f`，v3 `8f07c605dddb7da0b3ae45a7e4d429a78530cd30fef970abc07c52770332a3a4`（均为 101,877,185 字节）。

### 用法
先按上文生成 FINAL35-lite + Mark2 v15 固件，再对其打补丁。`--tools` 需指向同一个同时含有 `decrypt_firmware.py`、`repack_firmware.py`、`nikon_key.json`、`sig_z9.json` 的目录；`vendor/z9-firmware-toolkit/tools/` 正好满足：

```bash
python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --out /path/outside/repo/base_lite.bin
python3 reclimit-360min-v3/patch_reclimit_v3.py --in /path/outside/repo/base_lite.bin --tools vendor/z9-firmware-toolkit/tools --out /path/outside/repo/Z_9_0532.bin
# v2（只有录制上限，长片不能机内回放）：
python3 reclimit-360min-v2/patch_reclimit_v2.py --in /path/outside/repo/base_lite.bin --tools vendor/z9-firmware-toolkit/tools --out /path/outside/repo/Z_9_0532_v2.bin
```

详细说明见 `reclimit-360min-v2/README_RECLIMIT_V2.md` 和 `reclimit-360min-v3/README_RECLIMIT_V3.md`。

## New: recording-limit patch v2 and long-clip in-camera playback fix v3

Single-clip recording patches applied on top of the FINAL35-lite + Mark2 v15 firmware (SHA-256 `be88e306…e521`). This repository ships only the patch scripts and notes, no firmware.

### v2: removes the 125-minute recording limit
- Stock firmware stops a single clip at 125 min (7,500,000 ms). v1 changed only the UI timer / session stop (Layer 1, `0x40727180`), and test files still stopped writing at 7500.493 s.
- v2 (`reclimit-360min-v2/patch_reclimit_v2.py`) changes three layers: Layer 1 UI timer and MOVR/PRRS session stop at `0x40727180` (125 -> 360 min); Layer 2 MOVR/PRRS writer max_frames ceiling at `0x40727364` (125m01s -> 360m01s); Layer 3 eight call sites of the MOV writer dynamic sample-table buffer (126 min / 19.21 MiB -> 362 min / 55.06 MiB).
- Real-camera result (2026-12-31): v2 records past 125 min (`Z91_3382.MOV` reached 159.36 min with an intact structure), but files longer than about 125 min could not be played back in the camera and had to be viewed on a computer; shorter files played back in the camera normally.

### v3: long clips over 125 minutes play back in the camera
- Root cause: `build_chunk_tables` (`0x40cec4d0`) in the in-camera playback demuxer hard-codes the audio and metadata chunk-count limit at **15,750** (about 126 min). `Z91_3382.MOV` has 19,105 audio chunks, so the demuxer returned error 6 and refused playback.
- Fix (Layer 4, `reclimit-360min-v3/patch_reclimit_v3.py`): repartition the video, audio and metadata chunk tables inside the existing demuxer struct (total size `0x3955f8`), raising the audio/metadata limit from 15,750 to **45,250** (about 360 min); the video table becomes 848,197. **12 instructions** change (8 in `0x40cec4d0`, 4 in `0x40ce8030`), with no extra memory. v3 also includes v2 Layers 1+2+3.
- Real-camera verification (2026-12-31, confirmed by the camera owner): with v3 the camera records past 125 minutes and plays such long clips back in the camera.
- Output SHA-256: v2 `8c0790a4b13f5ae8052bd296aee1737ce0bc292a5361409af0a47226bcf34b7f`, v3 `8f07c605dddb7da0b3ae45a7e4d429a78530cd30fef970abc07c52770332a3a4` (both 101,877,185 bytes).

### Usage
Build the FINAL35-lite + Mark2 v15 firmware as described above, then patch it. `--tools` must point to one directory that contains `decrypt_firmware.py`, `repack_firmware.py`, `nikon_key.json` and `sig_z9.json` together; `vendor/z9-firmware-toolkit/tools/` does:

```bash
python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --out /path/outside/repo/base_lite.bin
python3 reclimit-360min-v3/patch_reclimit_v3.py --in /path/outside/repo/base_lite.bin --tools vendor/z9-firmware-toolkit/tools --out /path/outside/repo/Z_9_0532.bin
```

See `reclimit-360min-v2/README_RECLIMIT_V2.md` and `reclimit-360min-v3/README_RECLIMIT_V3.md` for details.

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)), because the vendored Mark2 v15 source is GPL-3.0-or-later. The vendored z9-firmware-toolkit files remain under the MIT License (\`vendor/z9-firmware-toolkit/LICENSE\`).
