# Nikon Z9 C5.32 Single-Clip Recording Limit Patch v2 (Layers 1 + 2 + 3, 360 min)

## Why v1 Stopped Writing at 125 min (7500.493 s)
- Hardware test on v1 (d937e9eb, patched only Layer 1 at 0x40727180): UI timer continued past 125 min, but Z91_3371.MOV (HEVC 1080p 23.976p + PCM s24le) contained exactly 7500.493 s (179,832 frames = 14,986 x 12-frame GOPs, mdat = 8.28 GB = duration x bitrate; no data written after 125 min).
- Root cause: sister function 0x4072734c (VA 0x40727364..0x40727368) still returned 0x007274C8 = 7,501,000 ms (125m01s), which MOVR (0x40d0ad94) converted via ms_to_frames -> max_frames for the MOV writer (0x40349dec), and PRRS stored in [start_rec+0x48].

## Patch Summary (v2: 48 bytes patched across 12 sites, zero conflict with FINAL35-lite + MARK2 V15)
- Layer 1 (UI timer & MOVR/PRRS session stop): VA 0x40727180..0x40727187 -> 5292E008 72A02928 (21,600,000 ms = 360 min).
- Layer 2 (MOVR/PRRS writer max_frames ceiling): VA 0x40727364..0x4072736b -> 52935D08 72A02928 (21,601,000 ms = 360m01s).
- Layer 3 (MOV writer dynamic sample-table DDR buffer): 8 writer call sites to 0x40cf4410 (0x40cf5f60, 0x40cf6088, 0x40cf618c, 0x40d19ee4, 0x40d1b054, 0x403483b0, 0x40348744, 0x40348de0): 321F17E0 (orr w0, wzr, #0x7e = 126 min, 19.21 MiB) -> 52802D40 (movz w0, #362, 55.06 MiB, +35.85 MiB dynamic DDR; 2,606,400 video entries + 45,250 audio/meta entries).
- In-camera MOV playback demuxer (0x40cec4d0 fixed 3.75 MB struct + 0x40cf6044/0x40cf8000) left untouched for memory safety.

## Candidate Output (on m1, not committed to git)
- Path: Z_9_0532.bin (101,877,185 bytes; not distributed)
- SHA-256: 8c0790a4b13f5ae8052bd296aee1737ce0bc292a5361409af0a47226bcf34b7f
- Base verified firmware untouched: be88e306cbd4a42412b66ec1f15566f4b1a6c9a1a6ab2876f313d281b2f3e521

## Real-camera result (2026-12-31, confirmed by the camera owner)
- With v2 (SHA-256 8c0790a4b13f5ae8052bd296aee1737ce0bc292a5361409af0a47226bcf34b7f) the camera can record past 125 min: Z91_3382.MOV reached 159.36 min (36.18 GB) and the file structure is intact.
- Files longer than about 125 min could not be played back in the camera and had to be viewed on a computer; shorter files (e.g. Z91_3383.MOV) still played back in the camera.
- Root cause: build_chunk_tables (0x40cec4d0) in the in-camera playback demuxer hard-codes the audio and metadata chunk-count limit at 15,750. Z91_3382.MOV has 19,105 audio chunks, so the demuxer returned error 6 and refused playback.
- Fixed in v3, see ../reclimit-360min-v3/.
- Note: precheck.log produced by verify_final.py reports 2 FAIL lines because that checker counts the recording-limit patch bytes as non-FINAL35 bytes; this is expected. The patch script's own static checks pass.
