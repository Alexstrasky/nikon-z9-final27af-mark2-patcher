#!/usr/bin/env python3
"""Build the FINAL27_AF + Mark2 v15 merged Nikon Z9 C5.32 firmware locally.

Usage:
  python3 build_merged.py --official /path/to/official/Z_9_0532.bin --out /path/outside/repo/Z_9_0532.bin

Input (SHA-256):
  official C5.32  2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81
Expected output:  7084709a99d232ff5635e1a0d2c9bd9b89d9fd522f052f9e1c51d28af7ce75fe (101,877,185 bytes)

Steps:
  1. check the official Z_9_0532.bin (size + SHA-256)
  2. regenerate FINAL27_AF from it with the upstream final27_af.patch.gz
  3. rebuild the Mark2 v15 MAIN module from the official MAIN module with the
     upstream frozen mark2 v15 source (needs aarch64-linux-gnu-gcc/binutils)
  4. merge exactly as the original merge_final27af_mark2.py did, reseal CRCs and
     header digest, re-encrypt, and check the output SHA-256

Never writes to the input file; refuses to overwrite an existing --out.
Intermediate files live in a temporary directory and are deleted afterwards.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z9_common as C  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--official", required=True, help="your official Nikon Z9 C5.32 Z_9_0532.bin")
ap.add_argument("--out", required=True, help="output path (must not exist; keep it outside this repository)")
a = ap.parse_args()
if os.path.exists(a.out):
    sys.exit("refusing to overwrite existing output: " + a.out)

official = C.read_official(a.official)
with C.WorkDir() as wd:
    final27, mark2_eg, _ = C.regenerate_inputs(official, wd)
    print("FINAL27_AF regenerated  sha256", C.sha256(final27))
    print("Mark2 v15 MAIN rebuilt  sha256", C.sha256(mark2_eg))
    out, changed, delta = C.merge(final27, mark2_eg, official)

h = C.sha256(out)
outdir = os.path.dirname(os.path.abspath(a.out))
os.makedirs(outdir, exist_ok=True)
with open(a.out, "xb") as f:
    f.write(out)
print("Mark2 bytes copied in prefix:", changed, " tail bytes:", delta)
print("output:", a.out, len(out), "bytes  sha256", h)
ok = h == C.SHA["out"] and len(out) == C.OUT_SIZE
print("matches expected:", ok)
sys.exit(0 if ok else 1)
