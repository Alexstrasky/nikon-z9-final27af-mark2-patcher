#!/usr/bin/env python3
"""Build FINAL35-lite (no Open Gate code/menu patches, no ProRes 422 LT/Proxy, H.265 5-tier menu + row highlight)
+ Mark2 v15 + string-ID fix, for Nikon Z9 C5.32, from your own official Z_9_0532.bin.

Usage:
  python3 build_noog_noprores_mark2.py --official /path/Z_9_0532.bin --out /path/outside/repo/Z_9_0532.bin [--mark2 /path/mark2_v15/Z_9_0532.bin]

Inputs (read only):
  --official : official Nikon Z9 C5.32 Z_9_0532.bin (SHA-256 2f13e75d...d81)
Everything else is regenerated locally from data vendored in this repository:
  base_v3        : official + vendor/z9-firmware-toolkit-v2.1.0-dev/patches/base_v3.patch.gz
  stage_subset   : base_v3 + og_slots_labels + h265_prores_vft34 + log_tone + flash_fix_b3 + af_models
                   + qdata_models, built with the upstream dev/tools/gate.py and feature files
  Mark2 v15      : MAIN module rebuilt from the official MAIN module + vendored frozen Mark2 v15 source
Steps:
  A. strip ProRes 422 LT / Proxy rows (rows 4,5: keys 0x30CA/0x30CB) from the VFT row array 0x40B71200 and
     item-pointer array 0x40B71500; rows 6..16 move up by 2; page count 17 -> 15 (0x44D1CE40).
  A2. H.265 row highlight (prores_ui_row, key-based) from features/final35/09_prores_ui_row.json.
  B. merge Mark2 v15 (abort on conflicting bytes, copy Mark2 diffs, append tail).
  C. sidfix: relocate every remaining u32 reference to sid 3206..3212 in data added by the included patches
     to 3246..3252, rewrite shared text tail from t[3246], recompute t[3247..3266] for all 29 languages.
  D. reseal module CRCs, package CRC, header SHA-1; re-encrypt; verify roundtrip.
Never writes to inputs; refuses to overwrite an existing output. Intermediate files are kept in a
temporary directory and removed afterwards.
"""
import sys, os, struct, binascii, hashlib, argparse, json, shutil, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.join(HERE, 'vendor', 'z9-firmware-toolkit-v2.1.0-dev')
sys.path.insert(0, HERE)
import z9_common as C  # noqa: E402  (also provides decrypt_firmware/repack_firmware)
fw, rp = C.fw, C.rp
sys.path.insert(0, os.path.join(DEV, 'tools'))
import z9strings as z  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--official', required=True, help='your official Nikon Z9 C5.32 Z_9_0532.bin')
ap.add_argument('--out', required=True, help='output path (must not exist; keep it outside this repository)')
ap.add_argument('--mark2', help='optional: a Mark2 v15 Z_9_0532.bin you built yourself with the upstream '
                's3lemming/z9-firmware-patch v15 (SHA-256 1885ee06...1fe4); default: rebuild Mark2 v15 '
                'from the vendored source (needs the AArch64 cross toolchain)')
a = ap.parse_args()
OUT = os.path.abspath(a.out)
if os.path.exists(OUT):
    sys.exit('refusing to overwrite existing output: ' + OUT)
official_raw = C.read_official(a.official)

SHA_V3 = '34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2'
SHA_SUB = 'f900c925e42925db1142be49e241efda589968c608ed435aab91909afbf8ee27'
SHA_OUT = 'be88e306cbd4a42412b66ec1f15566f4b1a6c9a1a6ab2876f313d281b2f3e521'
LITE_FEATURES = ['01_og_slots_labels', '06_h265_prores_vft34', '07_log_tone', '10_flash_fix_b3',
                 '13_af_models', '14_qdata_models']

_tmp = tempfile.mkdtemp(prefix='z9-final35-lite-')
try:
    # gate.py writes its dry-run/report files next to itself: work on a temporary copy of the vendored dev kit
    dev_tmp = os.path.join(_tmp, 'dev')
    shutil.copytree(DEV, dev_tmp, ignore=shutil.ignore_patterns('__pycache__', 'out_gate'))
    V3 = os.path.join(_tmp, 'base_v3.bin')
    p = subprocess.run([sys.executable, '-B', os.path.join(dev_tmp, 'tools/apply_patch.py'), a.official,
                        os.path.join(dev_tmp, 'patches/base_v3.patch.gz'), V3, '--expect-sha256', SHA_V3],
                       capture_output=True, text=True)
    if p.returncode != 0 or not os.path.exists(V3):
        sys.exit('error: base_v3 generation failed:\n' + p.stdout + p.stderr)
    SUB = os.path.join(_tmp, 'stage_subset.bin')
    p = subprocess.run([sys.executable, '-B', os.path.join(dev_tmp, 'tools/gate.py'), '--base', V3, '--out', SUB]
                       + [os.path.join(dev_tmp, 'features/final35', f + '.json') for f in LITE_FEATURES],
                       capture_output=True, text=True)
    if p.returncode != 0 or not os.path.exists(SUB):
        sys.exit('error: stage_subset generation failed:\n' + p.stdout[-3000:] + p.stderr[-2000:])
    if a.mark2:
        m_raw = open(a.mark2, 'rb').read()
        if hashlib.sha256(m_raw).hexdigest() != C.SHA['mark2']:
            sys.exit('error: --mark2 is not the Mark2 v15 Z9 C5.32 firmware (sha256 %s)' % hashlib.sha256(m_raw).hexdigest())
        mark2_eg = C.eg_of_plain(fw.decrypt(m_raw, *fw.load_key(os.path.join(DEV, 'nikon_key.json'))))
    else:
        mark2_eg = C.build_mark2_eg(C.decrypt(official_raw), _tmp)
    if hashlib.sha256(mark2_eg).hexdigest() != C.SHA['mark2_eg']:
        sys.exit('error: Mark2 v15 MAIN module SHA-256 mismatch')

    key = fw.load_key(os.path.join(DEV, 'nikon_key.json')); k8 = rp.load_sig(os.path.join(DEV, 'sig_z9.json'))
    raw = {SUB: open(SUB, 'rb').read(), 'mark2_eg': mark2_eg, 'official': official_raw, V3: open(V3, 'rb').read()}
    assert hashlib.sha256(raw[V3]).hexdigest() == SHA_V3, 'base_v3'
    assert hashlib.sha256(raw[SUB]).hexdigest() == SHA_SUB, 'stage_subset'
    print('base_v3 regenerated     sha256', SHA_V3)
    print('stage_subset regenerated sha256', SHA_SUB)
    print('Mark2 v15 MAIN rebuilt  sha256', hashlib.sha256(mark2_eg).hexdigest())
    P = {SUB: fw.decrypt(raw[SUB], *key), V3: fw.decrypt(raw[V3], *key), 'official': fw.decrypt(official_raw, *key)}
    MARK2, OFFICIAL = 'mark2_eg', 'official'

    def egspan(pl):
        mods = fw.validate_firmware(memoryview(pl)[0x20:])
        m = [m for m in mods if m[0].startswith('eg')][0]
        return 0x20 + m[1], m[2], mods
    BASE = 0x40160000
    ss, sL, smods = egspan(P[SUB]); m_eg_full = mark2_eg; mL = len(m_eg_full); os_, oL, _ = egspan(P[OFFICIAL]); vs, vL, _ = egspan(P[V3])
    assert sL == oL == vL
    sub_eg = bytearray(P[SUB][ss:ss + sL])

    # ---- Step A: strip LT/Proxy rows ----
    def off(va): return va - BASE
    ROW, PTR, CNT = 0x40B71200, 0x40B71500, 0x44D1CE40
    rows = [bytes(sub_eg[off(ROW) + 44 * i: off(ROW) + 44 * (i + 1)]) for i in range(17)]
    ptrs = [bytes(sub_eg[off(PTR) + 8 * i: off(PTR) + 8 * (i + 1)]) for i in range(17)]
    keys = [struct.unpack_from('<I', r, 0x18)[0] for r in rows]
    assert keys[4] == 0x30CA and keys[5] == 0x30CB, [hex(k) for k in keys]
    assert struct.unpack_from('<H', sub_eg, off(CNT))[0] == 17
    keep = [i for i in range(17) if i not in (4, 5)]
    new_rows = b''.join(rows[i] for i in keep) + b'\0' * (44 * 2)
    new_ptrs = b''.join(ptrs[i] for i in keep) + b'\0' * 16
    sub_eg[off(ROW):off(ROW) + 44 * 17] = new_rows
    sub_eg[off(PTR):off(PTR) + 8 * 17] = new_ptrs
    struct.pack_into('<H', sub_eg, off(CNT), 15)
    print('strip: removed VFT rows 4,5 (LT/Proxy); kept rows', keep, '; count 17 -> 15')

    # ---- Step A2: H.265 row highlight (prores_ui_row, key-based: S_ENTRY returns the menu item key in w20) ----
    # S_ENTRY maps format==3 && tier 1..5 -> key 0x30C4..0x30C8 (the five H.265 rows, keys unchanged by the row strip).
    # LT/Proxy branches return keys 0x30CA/0x30CB which no longer exist as rows; prores_core is excluded so grade 3/4 is not set.
    # prores_ui_row highlight bytes (hook 0x40564628/2C and the 168-byte S_ENTRY at 0x40B70200) come from the
    # upstream feature file instead of a pre-built FINAL35 image.
    _hl = {int(p['eg_offset'], 16): bytes.fromhex(p['new']) for p in json.load(open(os.path.join(DEV, 'features/final35/09_prores_ui_row.json')))['patch']}
    assert set(_hl) == {0x404628, 0x40462C, 0xA10200}, sorted(hex(k) for k in _hl)
    HK0 = 0x40564628 - BASE
    f35_eg = bytearray(sL)
    f35_eg[HK0:HK0 + 4] = _hl[0x404628]; f35_eg[HK0 + 4:HK0 + 8] = _hl[0x40462C]
    f35_eg[off(0x40B70200):off(0x40B70200) + 168] = _hl[0xA10200]
    assert len(_hl[0xA10200]) == 168
    HK, CV = HK0, off(0x40B70200)
    assert bytes(sub_eg[HK:HK + 8]) == bytes.fromhex('a00bfa9708040051'), 'hook site not stock'
    assert f35_eg[HK:HK + 8] == bytes.fromhex('f62e18940a000014'), 'unexpected FINAL35 hook'
    assert not any(sub_eg[CV:CV + 168]), 'cave 0x40B70200 not empty'
    sub_eg[HK:HK + 8] = f35_eg[HK:HK + 8]
    sub_eg[CV:CV + 168] = f35_eg[CV:CV + 168]
    print('highlight: hook 0x40564628 -> bl 0x40B70200; 0x4056462C -> b 0x40564654; S_ENTRY 168 B copied from FINAL35')

    # ---- Step B: merge Mark2 ----
    delta = mL - oL
    m_eg = m_eg_full; o_eg = P[OFFICIAL][os_:os_ + oL]
    OLD_CRC = range(oL - 2, oL)
    conflicts = [i for i in range(sL) if m_eg[i] != o_eg[i] and sub_eg[i] != o_eg[i] and sub_eg[i] != m_eg[i] and i not in OLD_CRC]
    if conflicts: sys.exit('CONFLICT: %d bytes' % len(conflicts))
    new_eg = bytearray(sub_eg); changed = 0; overlap_same = 0
    for i in range(sL):
        if m_eg[i] != o_eg[i]:
            if sub_eg[i] != o_eg[i]: overlap_same += 1
            new_eg[i] = m_eg[i]; changed += 1
    new_eg = new_eg + bytearray(m_eg[sL:])
    print('merge: Mark2 bytes copied in prefix:', changed, ' tail bytes:', delta, ' overlapping bytes with same value:', overlap_same, ' conflicts:', len(conflicts))

    # ---- Step C: sidfix ----
    eg = new_eg
    SIDFIX_MAP = {3206: 3246, 3207: 3247, 3208: 3248, 3209: 3249, 3210: 3250, 3211: 3251, 3212: 3252}
    TABDIR_VA, BLOBDIR_VA, N_LANG, TAB_STRIDE = 0x42752600, 0x42DF4AC0, 29, 0x330c
    N_ENTRY = TAB_STRIDE // 4
    TEXT_END = 0x4347A770
    BLANK = ' '.encode('utf-16-le')
    v3_eg = P[V3][vs:vs + vL]
    refs = []
    for s in range(4):
        for o in range(s, sL - 4, 4):
            v = struct.unpack_from('<I', sub_eg, o)[0]
            # only the h265_prores_vft34 data cave; language offset tables and model weights contain
            # coincidental values in 3206..3212 and must not be touched
            if v in SIDFIX_MAP and struct.unpack_from('<I', v3_eg, o)[0] != v and 0x40B71000 - BASE <= o < 0x40B72000 - BASE:
                refs.append((o, v))
    refs.sort()
    assert [v for _, v in refs] == [3206, 3207, 3208, 3209, 3210, 3211, 3212], refs
    for o, v in refs: print('  ref eg+0x%x VA 0x%x sid %d' % (o, BASE + o, v))
    def u64(va): return struct.unpack_from('<Q', eg, va - BASE)[0]
    tabs = [u64(TABDIR_VA + 8 * i) for i in range(N_LANG)]
    blobs = [u64(BLOBDIR_VA + 8 * i) for i in range(N_LANG)]
    assert tabs == [0x40900000 + i * TAB_STRIDE for i in range(N_LANG)], 'unexpected table layout'
    T = [list(struct.unpack_from('<%di' % N_ENTRY, eg, tabs[L] - BASE)) for L in range(N_LANG)]
    def raw_text(L, sid):
        b = blobs[L] - BASE
        return bytes(eg[b + T[L][sid]: b + T[L][sid + 1]])
    for sid in range(3205, 3267):
        assert len({blobs[L] + T[L][sid] for L in range(N_LANG)}) == 1, sid
    start_va = blobs[0] + T[0][3246]; old_end_va = blobs[0] + T[0][3266]
    assert start_va == 0x434324EE, hex(start_va)
    src = {old: raw_text(0, old) for old in SIDFIX_MAP}
    for old in SIDFIX_MAP: assert all(raw_text(L, old) == src[old] for L in range(N_LANG))
    og_titles = [raw_text(0, sid) for sid in (3263, 3264, 3265)]
    for sid in range(3246, 3263): assert raw_text(0, sid) == BLANK, sid
    pieces = [(new, src[[o for o, n in SIDFIX_MAP.items() if n == new][0]]) for new in range(3246, 3253)]
    pieces += [(sid, BLANK) for sid in range(3253, 3263)]
    pieces += list(zip((3263, 3264, 3265), og_titles))
    new_block = b''.join(p for _, p in pieces)
    new_end_va = start_va + len(new_block)
    assert new_end_va <= TEXT_END
    assert not any(eg[old_end_va - BASE:new_end_va - BASE + 16])
    s0 = start_va - BASE
    eg[s0:s0 + len(new_block)] = new_block
    pos, cur = {}, start_va
    for sid, p in pieces:
        pos[sid] = cur; cur += len(p)
    pos[3266] = cur
    for L in range(N_LANG):
        for sid in range(3247, 3267):
            struct.pack_into('<i', eg, tabs[L] - BASE + 4 * sid, pos[sid] - blobs[L])
    for o, v in refs:
        assert struct.unpack_from('<I', eg, o)[0] == v
        struct.pack_into('<I', eg, o, SIDFIX_MAP[v])
    print('sidfix: relocated %d references; text tail 0x%x..0x%x' % (len(refs), start_va, new_end_va))
    zs = z.Z9Strings(bytes(eg))
    for L in range(N_LANG):
        for old, new in SIDFIX_MAP.items(): assert zs.get_raw(new, L) == src[old]

    # ---- Step D: container ----
    body = bytearray(P[SUB][0x20:])
    bs = ss - 0x20
    body = body[:bs] + bytes(eg) + body[bs + sL:]
    eg_off = [m for m in smods if m[0].startswith('eg')][0][1]
    count = struct.unpack_from('>I', body, 0x20)[0]
    for i in range(count):
        e = 0x20 + 16 + i * 32
        name = body[e:e + 16].rstrip(b'\0').decode()
        o_, ln = struct.unpack_from('>II', body, e + 16)
        if name.startswith('eg'): struct.pack_into('>I', body, e + 20, ln + delta)
        elif o_ > eg_off: struct.pack_into('>I', body, e + 16, o_ + delta)
    for _, start, length in fw.parse_table(memoryview(body)):
        struct.pack_into('>H', body, start + length - 2, binascii.crc_hqx(bytes(body[start:start + length - 2]), 0))
    struct.pack_into('>H', body, len(body) - fw.TRAILER, binascii.crc_hqx(bytes(body[:-fw.TRAILER]), 0))
    plain_out = rp.sign(bytes(body), k8) + P[SUB][20:0x20] + bytes(body)
    out = fw.decrypt(plain_out, *key)
    assert fw.decrypt(out, *key) == plain_out
    with open(OUT, 'xb') as f: f.write(out)
    h = hashlib.sha256(out).hexdigest()
    print('output:', OUT, len(out), 'bytes  sha256', h)
    print('matches expected:', h == SHA_OUT and len(out) == 101877185)
finally:
    shutil.rmtree(_tmp, ignore_errors=True)
sys.exit(0 if h == SHA_OUT else 1)
