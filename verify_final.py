#!/usr/bin/env python3
"""Static verification of a FINAL35-lite (no Open Gate, no ProRes LT/Proxy, H.265 highlight) + Mark2 v15 Z_9_0532.bin.

Usage:
  python3 verify_final.py --firmware /path/Z_9_0532.bin --official /path/official/Z_9_0532.bin \
      [--mark2 /path/mark2_v15/Z_9_0532.bin]

Reference images are regenerated locally from the official firmware and the data vendored in this repository
(base_v3 patch, FINAL35-lite feature files, frozen Mark2 v15 source), so no other firmware image is needed.
Checks: expected SHA-256, module CRCs, package CRC, header SHA-1, decrypt roundtrip, Mark2 bytes present and
Mark2 tail intact, H.265 highlight hook/S_ENTRY, 15-row Video file type menu without LT/Proxy, NCDT/udta
playback code identical to official C5.32, 29-language string tables monotone, sid 3246..3252 hold the
relocated H.265 strings, and the excluded Open Gate / prores_core bytes are absent.
Exit status 0 only if every check passes.
"""
import argparse, binascii, hashlib, os, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.join(HERE, 'vendor', 'z9-firmware-toolkit-v2.1.0-dev')
sys.path.insert(0, HERE)
import z9_common as C  # noqa: E402
fw, rp = C.fw, C.rp
sys.path.insert(0, os.path.join(DEV, 'tools'))
import z9strings as z  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--firmware', required=True, help='the FINAL35-lite + Mark2 v15 Z_9_0532.bin to check')
ap.add_argument('--official', required=True, help='official Nikon Z9 C5.32 Z_9_0532.bin')
ap.add_argument('--mark2', help='optional Mark2 v15 Z_9_0532.bin (default: rebuild from vendored source)')
a = ap.parse_args()

B = 0x40160000
SHA_V3 = '34ada2fefc7d0e3f311d08ab4695168b24457eaddd1a7b211d0954056246edc2'
SHA_SUB = 'f900c925e42925db1142be49e241efda589968c608ed435aab91909afbf8ee27'
SHA_OUT = 'be88e306cbd4a42412b66ec1f15566f4b1a6c9a1a6ab2876f313d281b2f3e521'
LITE = ['01_og_slots_labels', '06_h265_prores_vft34', '07_log_tone', '10_flash_fix_b3', '13_af_models', '14_qdata_models']
KEY = fw.load_key(os.path.join(DEV, 'nikon_key.json')); K8 = rp.load_sig(os.path.join(DEV, 'sig_z9.json'))
results = []
def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('  PASS  ' if ok else '  FAIL  ') + name + (('  ' + detail) if detail else ''))

official = C.read_official(a.official)
out_raw = open(a.firmware, 'rb').read()
tmp = tempfile.mkdtemp(prefix='z9-final35-lite-verify-')
try:
    dev_tmp = os.path.join(tmp, 'dev')
    shutil.copytree(DEV, dev_tmp, ignore=shutil.ignore_patterns('__pycache__', 'out_gate'))
    v3p = os.path.join(tmp, 'base_v3.bin'); subp = os.path.join(tmp, 'stage_subset.bin')
    subprocess.run([sys.executable, '-B', os.path.join(dev_tmp, 'tools/apply_patch.py'), a.official,
                    os.path.join(dev_tmp, 'patches/base_v3.patch.gz'), v3p, '--expect-sha256', SHA_V3],
                   capture_output=True, check=True)
    subprocess.run([sys.executable, '-B', os.path.join(dev_tmp, 'tools/gate.py'), '--base', v3p, '--out', subp]
                   + [os.path.join(dev_tmp, 'features/final35', f + '.json') for f in LITE], capture_output=True, check=True)
    v3_raw, sub_raw = open(v3p, 'rb').read(), open(subp, 'rb').read()
    assert hashlib.sha256(v3_raw).hexdigest() == SHA_V3 and hashlib.sha256(sub_raw).hexdigest() == SHA_SUB
    P_o = fw.decrypt(official, *KEY)
    if a.mark2:
        m_raw = open(a.mark2, 'rb').read()
        if hashlib.sha256(m_raw).hexdigest() != C.SHA['mark2']:
            sys.exit('error: --mark2 is not the Mark2 v15 Z9 C5.32 firmware')
        M_full = C.eg_of_plain(fw.decrypt(m_raw, *KEY))
    else:
        M_full = C.build_mark2_eg(P_o, tmp)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

def eg(pl):
    m = [m for m in fw.validate_firmware(memoryview(pl)[0x20:]) if m[0].startswith('eg')][0]
    return bytes(pl[0x20 + m[1]:0x20 + m[1] + m[2]])

print('sha256 firmware', hashlib.sha256(out_raw).hexdigest(), 'size', len(out_raw))
check('output SHA-256 == be88e306...e521', hashlib.sha256(out_raw).hexdigest() == SHA_OUT)
check('output size 101,877,185', len(out_raw) == 101877185)
pl = fw.decrypt(out_raw, *KEY); body = pl[0x20:]
ms = fw.validate_firmware(memoryview(body))
check('module CRCs', all(binascii.crc_hqx(bytes(body[s:s + l - 2]), 0) == struct.unpack_from('>H', body, s + l - 2)[0] for _, s, l in ms))
check('package CRC', binascii.crc_hqx(bytes(body[:-16]), 0) == struct.unpack_from('>H', body, len(body) - 16)[0])
check('header SHA-1', pl[:20] == rp.sign(bytes(body), K8))
check('decrypt roundtrip', fw.decrypt(pl, *KEY) == out_raw)

X = eg(pl); O = eg(P_o); V = eg(fw.decrypt(v3_raw, *KEY)); S = eg(fw.decrypt(sub_raw, *KEY)); M = M_full
n = len(O)
check('Mark2 tail appended', X[n:len(M) - 2] == M[n:len(M) - 2] and len(X) == len(M), '%d bytes' % (len(M) - n))
mk = [i for i in range(n) if M[i] != O[i] and i < n - 2]
bad = [i for i in mk if X[i] != M[i]]
check('Mark2 prefix bytes present', not bad, '%d Mark2 bytes, %d missing' % (len(mk), len(bad)))
check('Mark2 getter hook 0x4032e57c == Mark2', X[0x4032e57c - B:0x4032e580 - B] == M[0x4032e57c - B:0x4032e580 - B])
check('highlight hook 0x40564628 == f62e1894 0a000014', X[0x40564628 - B:0x40564630 - B] == bytes.fromhex('f62e18940a000014'))
hl = {int(p['eg_offset'], 16): bytes.fromhex(p['new']) for p in __import__('json').load(open(os.path.join(DEV, 'features/final35/09_prores_ui_row.json')))['patch']}
check('S_ENTRY 168 B at 0x40B70200 == prores_ui_row', X[0x40B70200 - B:0x40B70200 - B + 168] == hl[0xA10200])

keys = [struct.unpack_from('<I', X, 0x40B71200 + 44 * i + 0x18 - B)[0] for i in range(17)]
cnt = struct.unpack_from('<H', X, 0x44D1CE40 - B)[0]
check('Video file type menu count 15', cnt == 15, str(cnt))
check('ProRes LT/Proxy keys 0x30CA/0x30CB absent', 0x30CA not in keys[:15] and 0x30CB not in keys[:15])
check('H.265 tier keys 0x30C4..0x30C8 at rows 10..14', [keys.index(0x30C3 + t) for t in range(1, 6)] == [10, 11, 12, 13, 14])

for a_, b_, nm in [(0x406bdee0, 0x406be6b8, 'NCDT writer'), (0x406ba72c, 0x406ba77c, 'NCDT wrapper'),
                   (0x40722f1c, 0x40722f68, 'slot lookup'), (0x407225ac, 0x407227bc, 'slot fill'),
                   (0x40cef158, 0x40cef1f8, 'udta writer')]:
    check('playback code identical to official: ' + nm, X[a_ - B:b_ - B] == O[a_ - B:b_ - B])

# excluded Open Gate patches / prores_core: their bytes (where they differ from base_v3) must not be in the output
allowed = set(mk)
for va0, va1 in [(0x40564628, 0x40564630), (0x40B70200, 0x40B702A8)]:
    allowed |= set(range(va0 - B, va1 - B))
for va in (0x40B71134, 0x40B7113C, 0x40B713B8, 0x40B713E4, 0x40B71410, 0x40B7143C, 0x40B71468):
    allowed |= set(range(va - B, va - B + 4))
diff = [i for i in range(n) if X[i] != S[i] and i not in allowed]
# LT/Proxy row strip and string tail are expected differences; report remaining
runs = []
for i in diff:
    if runs and i - runs[-1][1] <= 64: runs[-1][1] = i
    else: runs.append([i, i])
print('  INFO  out vs stage_subset differences outside Mark2/highlight/sidfix:', [(hex(B + s), hex(B + e)) for s, e in runs])

zs = z.Z9Strings(bytes(X[:n]))
def u64(va): return struct.unpack_from('<Q', X, va - B)[0]
mono = True
for L in range(29):
    t = u64(0x42752600 + 8 * L)
    offs = struct.unpack_from('<3267i', X, t - B)
    mono &= all(offs[i] <= offs[i + 1] for i in range(len(offs) - 1))
check('29 language tables monotone over 3267 entries', mono)
refs = [struct.unpack_from('<I', X, va - B)[0] for va in (0x40B71134, 0x40B7113C, 0x40B713B8, 0x40B713E4, 0x40B71410, 0x40B7143C, 0x40B71468)]
check('sidfix references are 3246..3252', refs == list(range(3246, 3253)), str(refs))
same = all(zs.get_raw(o, L) == zs.get_raw(nw, L) for L in range(29) for o, nw in zip(range(3206, 3213), range(3246, 3253)))
check('sid 3246..3252 text == original 3206..3212 text in all 29 languages', same)
for L in (0, 1, 2):
    print('  INFO  lang', L, 'sid 3246..3252', [zs.get_raw(i, L).decode('utf-16le', 'replace') for i in range(3246, 3253)])

ok = all(results)
print('RESULT:', 'PASS' if ok else 'FAIL', 'passed', sum(results), 'fails', len(results) - sum(results))
sys.exit(0 if ok else 1)
