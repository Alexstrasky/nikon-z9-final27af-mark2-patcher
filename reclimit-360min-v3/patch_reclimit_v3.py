#!/usr/bin/env python3
"""Nikon Z9 C5.32 single-clip video recording time limit patcher (v3: Layers 1 + 2 + 3 + 4).

Layer 1 (UI timer & MOVR/PRRS session stop):
  VA 0x40727180..0x40727187 (eg+0x5c7180): 7,500,000 ms (125 min) -> minutes * 60,000 ms
Layer 2 (MOVR/PRRS writer max_frames ceiling):
  VA 0x40727364..0x4072736b (eg+0x5c7364): 7,501,000 ms (125m01s) -> (minutes * 60 + 1) * 1,000 ms
Layer 3 (MOV writer dynamic sample-table DDR buffer):
  8 writer call sites passing 0x7e (126 min -> 19.21 MiB) to 0x40cf4410:
    0x40cf5f60, 0x40cf6088, 0x40cf618c, 0x40d19ee4, 0x40d1b054,
    0x403483b0, 0x40348744, 0x40348de0
  Patched from orr w0, wzr, #0x7e (0x321f17e0) -> movz w0, #(minutes + 2) (362 -> 55.06 MiB).
Layer 4 (In-camera MOV playback demuxer chunk-table repartitioning — zero extra DDR):
  Repartitions the 938,700 u32 slots in struct mov_demuxer [0x000ab8 .. 0x3955e8) without
  changing struct size (0x3955f8) or moov buffer size (15.63 MiB):
    - Audio & meta chunk tables: 15,750 -> (minutes + 2) * 125 entries (45,250 for 360 min), +1 sentinel
    - Video chunk table: 907,200 -> remaining slots - 1 (848,197 for 360 min), +1 sentinel
  12 instruction sites in 0x40cec4d0 (build_chunk_tables) and 0x40ce8030 (find_chunk_for_sample).

Read-only on --in; refuses to overwrite --out unless --force is passed.
"""
import argparse
import binascii
import hashlib
import os
import struct
import sys

BASE = 0x40160000

L1_VA = 0x40727180
L1_ORIG = (0x528E1C08, 0x72A00E48)  # 7,500,000 ms
L1_NEXT = 0x1A8D1116                # csel w22, w8, w13, ne

L2_VA = 0x40727364
L2_ORIG = (0x528E9908, 0x72A00E48)  # 7,501,000 ms
L2_NEXT = 0x1A9F1100                # csel w0, w8, wzr, ne

L3_SITES = (
    0x40CF5F60,
    0x40CF6088,
    0x40CF618C,
    0x40D19EE4,
    0x40D1B054,
    0x403483B0,
    0x40348744,
    0x40348DE0,
)
L3_ORIG = 0x321F17E0                # orr w0, wzr, #0x7e (126 min)

# Layer 4: struct mov_demuxer [0xab8 .. 0x3955e8)
DEMUX_VIDEO_OFF = 0x000AB8
DEMUX_STRUCT_END = 0x3955E8
DEMUX_TOTAL_U32 = (DEMUX_STRUCT_END - DEMUX_VIDEO_OFF) // 4  # 938,700

L4_ORIG = {
    0x40CEC520: 0x529AF7E9,  # mov  w9, #0xd7bf       (V_MAX_M1 lo)
    0x40CEC528: 0x72A001A9,  # movk w9, #0xd, lsl #16 (V_MAX_M1 hi)
    0x40CEC5C0: 0x5287B0B6,  # mov  w22, #0x3d85      (A_MAX_M1)
    0x40CEC5F8: 0x528D3719,  # mov  w25, #0x69b8      (AUDIO_OFF lo in build)
    0x40CEC60C: 0x72A006F9,  # movk w25, #0x37, lsl #16 (AUDIO_OFF hi in build)
    0x40CEC68C: 0x5287B0B6,  # mov  w22, #0x3d85      (M_MAX_M1)
    0x40CEC6E8: 0x528BFA19,  # mov  w25, #0x5fd0      (META_OFF lo in build)
    0x40CEC6FC: 0x72A00719,  # movk w25, #0x38, lsl #16 (META_OFF hi in build)
    0x40CE80AC: 0x528D3708,  # mov  w8, #0x69b8       (AUDIO_OFF lo in find)
    0x40CE80B4: 0x72A006E8,  # movk w8, #0x37, lsl #16 (AUDIO_OFF hi in find)
    0x40CE8064: 0x528BFA08,  # mov  w8, #0x5fd0       (META_OFF lo in find)
    0x40CE806C: 0x72A00708,  # movk w8, #0x38, lsl #16 (META_OFF hi in find)
}


def encode_movz_w(reg: int, val16: int) -> int:
    if not (0 <= reg <= 30 and 0 <= val16 <= 0xFFFF):
        raise ValueError(f"movz out of range: w{reg}, {val16:#x}")
    return 0x52800000 | (val16 << 5) | reg


def encode_movk_w_lsl16(reg: int, val16: int) -> int:
    if not (0 <= reg <= 30 and 0 <= val16 <= 0xFFFF):
        raise ValueError(f"movk out of range: w{reg}, {val16:#x}")
    return 0x72A00000 | (val16 << 5) | reg


def encode_movz_movk_w(reg: int, val32: int) -> tuple[int, int]:
    if not (0 < val32 <= 0xFFFFFFFF):
        raise ValueError(f"value out of u32 range: {val32}")
    return encode_movz_w(reg, val32 & 0xFFFF), encode_movk_w_lsl16(reg, (val32 >> 16) & 0xFFFF)


def main() -> None:
    ap = argparse.ArgumentParser(description="Patch Nikon Z9 C5.32 recording limit (v3: Layers 1+2+3+4)")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--minutes", type=int, default=360, help="New limit in minutes (default 360 = 6h; allowed 126..522)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    if not (126 <= a.minutes <= 522):
        sys.exit(f"Refusing --minutes {a.minutes}: keep within 126..522 (audio chunk limit must fit u16)")
    if os.path.realpath(a.inp) == os.path.realpath(a.out):
        sys.exit("Refusing to write to input file: " + a.out)
    if os.path.exists(a.out) and not a.force:
        sys.exit("Refusing to overwrite existing output (use --force): " + a.out)

    sys.path.insert(0, a.tools)
    import decrypt_firmware as fw
    import repack_firmware as rp

    key = fw.load_key(os.path.join(a.tools, "nikon_key.json"))
    k8 = rp.load_sig(os.path.join(a.tools, "sig_z9.json"))

    raw_in = open(a.inp, "rb").read()
    in_sha256 = hashlib.sha256(raw_in).hexdigest()
    plain_in = fw.decrypt(raw_in, *key)
    mods_in = fw.validate_firmware(memoryview(plain_in)[0x20:])
    eg_mod = [m for m in mods_in if m[0].startswith("eg")][0]
    eg_body_off, eg_len = eg_mod[1], eg_mod[2]

    body = bytearray(plain_in[0x20:])
    patched_ranges = []

    # Layer 1
    off1 = eg_body_off + (L1_VA - BASE)
    c0, c1, c2 = struct.unpack_from("<III", body, off1)
    if (c0, c1) != L1_ORIG or c2 != L1_NEXT:
        sys.exit(f"L1 mismatch at 0x{L1_VA:08x}: ({c0:08x}, {c1:08x}, {c2:08x})")
    l1_ms = a.minutes * 60 * 1000
    n0, n1 = encode_movz_movk_w(8, l1_ms)
    struct.pack_into("<II", body, off1, n0, n1)
    patched_ranges.append((0x20 + off1, 8))

    # Layer 2
    off2 = eg_body_off + (L2_VA - BASE)
    c0, c1, c2 = struct.unpack_from("<III", body, off2)
    if (c0, c1) != L2_ORIG or c2 != L2_NEXT:
        sys.exit(f"L2 mismatch at 0x{L2_VA:08x}: ({c0:08x}, {c1:08x}, {c2:08x})")
    l2_ms = (a.minutes * 60 + 1) * 1000
    m0, m1 = encode_movz_movk_w(8, l2_ms)
    struct.pack_into("<II", body, off2, m0, m1)
    patched_ranges.append((0x20 + off2, 8))

    # Layer 3
    table_min = a.minutes + 2
    l3_insn = encode_movz_w(0, table_min)
    for va in L3_SITES:
        off3 = eg_body_off + (va - BASE)
        cur, = struct.unpack_from("<I", body, off3)
        if cur != L3_ORIG:
            sys.exit(f"L3 mismatch at 0x{va:08x}: got 0x{cur:08x}, expected 0x{L3_ORIG:08x}")
        struct.pack_into("<I", body, off3, l3_insn)
        patched_ranges.append((0x20 + off3, 4))

    # Layer 4: playback demuxer chunk-table repartitioning
    a_max = table_min * 125
    m_max = table_min * 125
    a_slots = a_max + 1  # includes sentinel at index a_max
    m_slots = m_max + 1  # includes sentinel at index m_max
    v_slots = DEMUX_TOTAL_U32 - a_slots - m_slots
    v_max = v_slots - 1  # includes sentinel at index v_max
    audio_off = DEMUX_VIDEO_OFF + v_slots * 4
    meta_off = audio_off + a_slots * 4
    assert meta_off + m_slots * 4 == DEMUX_STRUCT_END
    assert 1 <= a_max - 1 <= 0xFFFF and 1 <= m_max - 1 <= 0xFFFF

    v_lo, v_hi = encode_movz_movk_w(9, v_max - 1)
    a_m1_w22 = encode_movz_w(22, a_max - 1)
    m_m1_w22 = encode_movz_w(22, m_max - 1)
    a_lo_25, a_hi_25 = encode_movz_movk_w(25, audio_off)
    m_lo_25, m_hi_25 = encode_movz_movk_w(25, meta_off)
    a_lo_8, a_hi_8 = encode_movz_movk_w(8, audio_off)
    m_lo_8, m_hi_8 = encode_movz_movk_w(8, meta_off)

    l4_new = {
        0x40CEC520: v_lo,
        0x40CEC528: v_hi,
        0x40CEC5C0: a_m1_w22,
        0x40CEC5F8: a_lo_25,
        0x40CEC60C: a_hi_25,
        0x40CEC68C: m_m1_w22,
        0x40CEC6E8: m_lo_25,
        0x40CEC6FC: m_hi_25,
        0x40CE80AC: a_lo_8,
        0x40CE80B4: a_hi_8,
        0x40CE8064: m_lo_8,
        0x40CE806C: m_hi_8,
    }
    for va, expected in L4_ORIG.items():
        off4 = eg_body_off + (va - BASE)
        cur, = struct.unpack_from("<I", body, off4)
        if cur != expected:
            sys.exit(f"L4 mismatch at 0x{va:08x}: got 0x{cur:08x}, expected 0x{expected:08x}")
        struct.pack_into("<I", body, off4, l4_new[va])
        patched_ranges.append((0x20 + off4, 4))

    # Recompute CRCs and header SHA-1
    for _, start, length in fw.parse_table(memoryview(body)):
        crc = binascii.crc_hqx(bytes(body[start : start + length - 2]), 0)
        struct.pack_into(">H", body, start + length - 2, crc)
    pkg_crc = binascii.crc_hqx(bytes(body[: -fw.TRAILER]), 0)
    struct.pack_into(">H", body, len(body) - fw.TRAILER, pkg_crc)

    plain_out = rp.sign(bytes(body), k8) + plain_in[20:0x20] + bytes(body)
    raw_out = fw.decrypt(plain_out, *key)
    assert fw.decrypt(raw_out, *key) == plain_out, "round-trip decrypt mismatch"

    mods_out = fw.validate_firmware(memoryview(plain_out)[0x20:])
    assert len(mods_out) == len(mods_in) == 6
    assert len(raw_out) == len(raw_in)
    assert hashlib.sha1(bytes(body) + k8).digest() == raw_out[:20]
    assert raw_out[20:32] == raw_in[20:32]

    # Exact plaintext diff verification
    eg_crc_abs = 0x20 + eg_body_off + eg_len - 2
    pkg_crc_abs = 0x20 + len(body) - fw.TRAILER
    allowed = set(range(0, 20)) | set(range(eg_crc_abs, eg_crc_abs + 2)) | set(range(pkg_crc_abs, pkg_crc_abs + 2))
    for st, ln in patched_ranges:
        allowed |= set(range(st, st + ln))
    diff_offs = [i for i in range(len(plain_in)) if plain_in[i] != plain_out[i]]
    unexpected = set(diff_offs) - allowed
    assert not unexpected, f"Unexpected plaintext diffs at: {sorted(unexpected)[:10]}"

    mode = "wb" if a.force else "xb"
    with open(a.out, mode) as f:
        f.write(raw_out)

    buf_bytes = ((table_min * 159280) + 78919) & ~0xF
    out_sha256 = hashlib.sha256(raw_out).hexdigest()
    print(f"Input  : {a.inp} (SHA-256: {in_sha256})")
    print(f"Layer 1: VA 0x{L1_VA:08x} -> 0x{n0:08x} 0x{n1:08x} ({l1_ms:,} ms = {a.minutes} min)")
    print(f"Layer 2: VA 0x{L2_VA:08x} -> 0x{m0:08x} 0x{m1:08x} ({l2_ms:,} ms = {a.minutes}m01s)")
    print(f"Layer 3: 8 sites -> 0x{l3_insn:08x} (movz w0, #{table_min}; writer table buf = {buf_bytes:,} B = {buf_bytes/1048576:.2f} MiB)")
    print(f"Layer 4: 12 sites (0x40cec4d0 + 0x40ce8030) -> video [0x{DEMUX_VIDEO_OFF:06x}..0x{audio_off:06x}) max={v_max:,}; audio [0x{audio_off:06x}..0x{meta_off:06x}) max={a_max:,}; meta [0x{meta_off:06x}..0x{DEMUX_STRUCT_END:06x}) max={m_max:,}")
    print(f"Output : {a.out} ({len(raw_out):,} bytes)")
    print(f"SHA-256: {out_sha256}")
    print(f"Static checks: PASS (6/6 module CRC16, pkg CRC16={pkg_crc:04x}, header SHA-1, round-trip XOR, exact diff={len(diff_offs)} bytes)")


if __name__ == "__main__":
    main()
