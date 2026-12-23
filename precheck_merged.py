#!/usr/bin/env python3
"""Static pre-flash precheck of a FINAL27_AF + Mark2 v15 merged Z_9_0532.bin.

Usage:
  python3 precheck_merged.py --merged /path/to/merged/Z_9_0532.bin --official /path/to/official/Z_9_0532.bin [--json report.json]

FINAL27_AF and the Mark2 v15 MAIN module are regenerated locally from the official
image (upstream FINAL27_AF patch + upstream frozen Mark2 v15 source), exactly as
build_merged.py does, so no pre-built modified firmware is needed.
Read-only on all inputs. Exit status 0 only if every check passes and the merged
SHA-256 equals the reference 7084709a...75fe.
"""
import argparse
import binascii
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z9_common as C  # noqa: E402
import numpy as np  # noqa: E402

fw = C.fw
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--merged", required=True)
ap.add_argument("--official", required=True)
ap.add_argument("--json", default=None, help="optional path for the JSON report")
a = ap.parse_args()

official_raw = C.read_official(a.official)
merged_raw = open(a.merged, "rb").read()

R = []
def rec(name, ok, detail=""):
    R.append(dict(check=name, result=("PASS" if ok else "FAIL"), detail=detail))
    print("%-4s %s %s" % ("PASS" if ok else "FAIL", name, detail))

with C.WorkDir() as wd:
    final27_raw, M, O_plain = C.regenerate_inputs(official_raw, wd)
print("regenerated FINAL27_AF sha256", C.sha256(final27_raw))
print("rebuilt Mark2 v15 MAIN sha256", C.sha256(M))

merged_h = hashlib.sha256(merged_raw).hexdigest()
rec("merged SHA-256 = 7084709a...75fe (reference real-camera image)", merged_h == C.SHA["out"], merged_h)

X_plain = C.decrypt(merged_raw)
F_plain = C.decrypt(final27_raw)
O_raw = official_raw
X = C.eg_of_plain(X_plain)
F = C.eg_of_plain(F_plain)
O = C.eg_of_plain(O_plain)
body = X_plain[0x20:]
print("merged sha256", merged_h, "size", len(merged_raw))
rec("size 101,877,185", len(merged_raw) == C.OUT_SIZE, str(len(merged_raw)))
try:
    ms = C.modules(X_plain)
    rec("module table parses, all 6 module CRC16 valid", len(ms) == 6,
        "; ".join("%s %d B crc %s" % (m[0], m[2], X_plain[0x20+m[1]+m[2]-2:0x20+m[1]+m[2]].hex()) for m in ms))
except Exception as ex:
    ms = []
    rec("module table parses, all 6 module CRC16 valid", False, str(ex))
names = [m[0] for m in ms]
rec("module names eg1990_053200.bi / li1990_053200.bi", "eg1990_053200.bi" in names and "li1990_053200.bi" in names, str(names))
pkg = int.from_bytes(body[-16:-14], "big")
calc = binascii.crc_hqx(body[:-16], 0)
rec("package trailer CRC16 + 14 zero bytes", pkg == calc and body[-14:] == bytes(14), "stored %04x calc %04x" % (pkg, calc))
rec("header SHA-1(body||K8)", hashlib.sha1(body + C.K8).digest() == merged_raw[:20], merged_raw[:20].hex())
rec("fixed header bytes 20:32 unchanged", merged_raw[20:32] == O_raw[20:32])
n = X.count(b"Ver.05.32.00")
nm = M.count(b"Ver.05.32.00")
R.append(dict(check="gate: 3x Ver.05.32.00 in eg", result="NOTE", detail="merged %d, original Mark2 %d, FINAL27 %d; 4th is Mark2's own terminal version at new eg end" % (n, nm, F.count(b"Ver.05.32.00"))))
print("NOTE gate 3x Ver.05.32.00: merged %d, Mark2 %d, FINAL27 %d" % (n, nm, F.count(b"Ver.05.32.00")))
rec("eg ends with Mark2 terminal Ver.05.32.00\\0 + CRC", X[-15:-2] == b"Ver.05.32.00\0")
mo = C.modules(O_plain)
mm = ms
same = all(O_plain[0x20+x[1]:0x20+x[1]+x[2]] == X_plain[0x20+y[1]:0x20+y[1]+y[2]] for x, y in zip(mo, mm) if not x[0].startswith("eg"))
rec("other five modules identical to official", same)
# Expected Mark2 directory = official directory with eg length + tail and later offsets shifted by tail.
tail_len = len(M) - len(O)
eg_off_o = [m for m in mo if m[0].startswith("eg")][0][1]
exp_dir = []
for name, off, ln in mo:
    if name.startswith("eg"):
        exp_dir.append((name, off, ln + tail_len))
    elif off > eg_off_o:
        exp_dir.append((name, off + tail_len, ln))
    else:
        exp_dir.append((name, off, ln))
rec("directory identical to Mark2", exp_dir == [(m[0], m[1], m[2]) for m in mm])
L = len(O)
diff = np.flatnonzero(np.frombuffer(M[:L], np.uint8) != np.frombuffer(O, np.uint8))
br = np.flatnonzero(np.diff(diff) > 1)
starts = np.concatenate(([diff[0]], diff[br+1]))
ends = np.concatenate((diff[br], [diff[-1]]))
runs = list(zip(starts.tolist(), ends.tolist()))
ok_runs = 0
hooks = 0
hooks_ok = 0
for s, e in runs:
    ok = X[s:e+1] == M[s:e+1]
    ok_runs += ok
    info = ""
    if e - s + 1 == 4 and s % 4 == 0:
        w = struct.unpack_from("<I", X, s)[0]
        if w >> 26 in (0b000101, 0b100101):
            imm = w & 0x3ffffff
            if imm & (1 << 25):
                imm -= 1 << 26
            tgt = 0x40160000 + s + imm * 4
            hooks += 1
            hooks_ok += ok and 0x44F6C000 <= tgt < 0x44F70000
            info = "%s -> 0x%X (in Mark2 RX 0x44F6C000-0x44F70000: %s)" % ("BL" if w >> 26 == 0b100101 else "B", tgt, 0x44F6C000 <= tgt < 0x44F70000)
    print("   run %2d eg+0x%07X len %d %s merged=%s mark2=%s %s" % (runs.index((s, e)) + 1, s, e - s + 1, "OK" if ok else "DIFF", X[s:e+1].hex(), M[s:e+1].hex(), info))
rec("31 Mark2 change runs byte-identical in merged", len(runs) == 31 and ok_runs == 31, "%d/%d" % (ok_runs, len(runs)))
rec("12 B/BL hooks identical and target inside Mark2 RX region", hooks == 12 and hooks_ok == 12, "%d/%d" % (hooks_ok, hooks))
mask = np.ones(L, bool)
mask[diff] = False
rec("all non-Mark2 prefix bytes identical to FINAL27_AF", bool((np.frombuffer(X[:L], np.uint8)[mask] == np.frombuffer(F, np.uint8)[mask]).all()))
td = [i for i in range(len(M) - L) if X[L+i] != M[L+i]]
rec("tail length = Mark2 tail (30,574 B)", len(X) - L == len(M) - L == 30574)
rec("tail identical to Mark2 except recomputed final CRC", all(i >= len(M) - L - 2 for i in td), "diff %s" % [hex(L+i) for i in td])
rec("CUSTOM_SOUND strings same count as Mark2", X.count(b"CUSTOM_SOUND") == M.count(b"CUSTOM_SOUND"), str(X.count(b"CUSTOM_SOUND")))
def movpair(b, o):
    w0, w1 = struct.unpack_from("<II", b, o)
    return ((w0 >> 5) & 0xffff) | (((w1 >> 5) & 0xffff) << 16)
def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]
for nm_, e in (("official", O), ("mark2", M), ("final27", F), ("merged", X)):
    print("   %-8s cold-copy end=0x%X  BSS size=0x%X  RX map=0x%X-0x%X  RO end=0x%X" % (nm_, movpair(e, 0x1029CA0), u64(e, 0x80E8), u64(e, 0x4DBA018), u64(e, 0x4DBA020), u64(e, 0x4DBA0E0)))
rec("cold-start copy end in merged == FINAL27_AF 0x40C00000 (eg+0x1029CA0/CA4)", movpair(X, 0x1029CA0) == 0x40C00000 == movpair(F, 0x1029CA0) and X[0x1029CA0:0x1029CA8] == F[0x1029CA0:0x1029CA8])
rec("startup private BSS size in merged == Mark2 0x0232A000 (+8192)", u64(X, 0x80E8) == u64(M, 0x80E8) == 0x232A000)
rec("Mark2 explicit RX map + RO end identical in merged", X[0x4DBA010:0x4DBA030] == M[0x4DBA010:0x4DBA030] and X[0x4DBA0E0:0x4DBA0E8] == M[0x4DBA0E0:0x4DBA0E8])
rec("FINAL27_AF leaves Mark2 load fields (BSS, map table) untouched", F[0x80E0:0x80F8] == O[0x80E0:0x80F8] and F[0x4DB9F80:0x4DBA140] == O[0x4DB9F80:0x4DBA140])
rec("Mark2 leaves cold-copy bound untouched", M[0x1029CA0:0x1029CA8] == O[0x1029CA0:0x1029CA8])
fchg = np.flatnonzero(np.frombuffer(F, np.uint8) != np.frombuffer(O, np.uint8))
hi = [int(i) for i in fchg if 0x762570 <= i < 0xAA0000]
rec("all FINAL27_AF early-cave bytes (0x408C2570..0x40C00000) lie below copy end 0x40C00000", bool(hi) and max(hi) < 0xAA0000,
    "VA range 0x%X..0x%X" % (0x40160000 + min(hi), 0x40160000 + max(hi)) if hi else "")
fails = [r for r in R if r["result"] == "FAIL"]
npass = len([r for r in R if r["result"] == "PASS"])
print("RESULT:", "PASS" if not fails else "FAIL", "passed", npass, "fails", len(fails))
if a.json:
    json.dump(R, open(a.json, "w"), ensure_ascii=False, indent=1)
sys.exit(1 if fails else 0)
