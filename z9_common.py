#!/usr/bin/env python3
"""Shared helpers for the FINAL27_AF + Mark2 v15 patcher.

Nothing in this repository is a Nikon firmware image. The two upstream inputs
that used to be supplied as pre-built firmware images are regenerated locally
from the user's own official Z_9_0532.bin:

  * FINAL27_AF  : official C5.32 + patches/final27_af.patch.gz
                  (monolight-33/z9-firmware-toolkit, commit 9b2303c, v1.2.0)
  * Mark2 v15   : official MAIN module compiled/patched by the frozen mark2 v15
                  source (s3lemming/z9-firmware-patch, commit 8ddc2e0)
"""
import binascii
import gzip
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLKIT = os.path.join(HERE, "vendor", "z9-firmware-toolkit")
TOOLS = os.path.join(TOOLKIT, "tools")
FINAL27_PATCH = os.path.join(TOOLKIT, "final27_af.patch.gz")
MARK2_SRC = os.path.join(HERE, "vendor", "z9-firmware-patch")

OFFICIAL_SIZE = 101846611
SHA = {
    "official": "2f13e75d38cd5b65da5b1f21a7828bc8a65ab17dc4c1b435b040ee62d2ed1d81",
    "final27": "03477ccb88578b73d84e57a7cf1658db3f22ae885578c2e4795786aaa532a1e1",
    "mark2": "1885ee0660bee56e6d3a4d359d70b00f7fbeba932fc6c22f104eb20d76581fe4",
    "mark2_eg": "29ba1d1474bed21c55e0dff9ddefa3ca8890944d9084fb4f445ceda46fa7c34b",
    "out": "7084709a99d232ff5635e1a0d2c9bd9b89d9fd522f052f9e1c51d28af7ce75fe",
}
OUT_SIZE = 101877185

sys.path.insert(0, TOOLS)
try:
    import numpy  # noqa: F401
except ImportError:
    sys.exit("error: NumPy is required (e.g. apt install python3-numpy, or pip install numpy)")
import decrypt_firmware as fw  # noqa: E402
import repack_firmware as rp  # noqa: E402

KEY = fw.load_key(os.path.join(TOOLS, "nikon_key.json"))
K8 = rp.load_sig(os.path.join(TOOLS, "sig_z9.json"))


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def read_official(path):
    raw = open(path, "rb").read()
    if len(raw) != OFFICIAL_SIZE or sha256(raw) != SHA["official"]:
        sys.exit("error: %s is not the official Nikon Z9 C5.32 Z_9_0532.bin "
                 "(size %d, sha256 %s)" % (path, len(raw), sha256(raw)))
    return raw


def decrypt(raw):
    return fw.decrypt(raw, *KEY)


def modules(plain):
    return fw.validate_firmware(memoryview(plain)[0x20:])


def eg_of_plain(plain):
    m = [m for m in modules(plain) if m[0].startswith("eg")][0]
    return plain[0x20 + m[1]:0x20 + m[1] + m[2]]


def apply_final27(official):
    """Apply the upstream Z9PATCH1 FINAL27_AF patch to the official image."""
    raw = gzip.open(FINAL27_PATCH, "rb").read()
    if raw[:8] != b"Z9PATCH1":
        sys.exit("error: bad FINAL27_AF patch magic")
    n, = struct.unpack_from("<I", raw, 8)
    off = 12
    out = bytearray(official)
    for _ in range(n):
        pos, ln = struct.unpack_from("<QI", raw, off)
        off += 12
        out[pos:pos + ln] = raw[off:off + ln]
        off += ln
    out = bytes(out)
    h = sha256(out)
    if h != SHA["final27"]:
        sys.exit("error: regenerated FINAL27_AF SHA-256 mismatch: " + h)
    return out


def check_mark2_toolchain():
    missing = [t for t in ("aarch64-linux-gnu-gcc", "aarch64-linux-gnu-ld", "aarch64-linux-gnu-objcopy")
               if shutil.which(t) is None]
    if missing:
        sys.exit("error: missing AArch64 cross tools: %s\n"
                 "  Ubuntu/Debian: sudo apt-get install gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu\n"
                 "  The frozen Mark2 v15 bytes are reproduced with GCC 13.3 (Ubuntu 24.04) and "
                 "binutils 2.42; other versions may be rejected by the upstream identity check."
                 % ", ".join(missing))


def build_mark2_eg(official_plain, workdir):
    """Build the Mark2 v15 MAIN module from the official MAIN module + upstream source."""
    check_mark2_toolchain()
    mod = os.path.join(workdir, "eg_official.bi")
    with open(mod, "wb") as f:
        f.write(eg_of_plain(official_plain))
    out = os.path.join(workdir, "mark2-build")
    cmd = [sys.executable, "-B", os.path.join(MARK2_SRC, "patch.py"), "build",
           "--module", mod, "--output", out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit("error: Mark2 v15 build failed:\n" + p.stdout + p.stderr)
    built = open(os.path.join(out, "eg1990_053200.bi"), "rb").read()
    h = sha256(built)
    if h != SHA["mark2_eg"]:
        sys.exit("error: rebuilt Mark2 v15 MAIN module SHA-256 mismatch: " + h)
    return built


class WorkDir:
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix="z9-f27m2-")
        return self.d

    def __exit__(self, *exc):
        shutil.rmtree(self.d, ignore_errors=True)
        return False


def merge(final27_raw, mark2_eg, official_raw):
    """FINAL27_AF base + every byte where Mark2 differs from official + Mark2 tail.

    Same algorithm as the original merge_final27af_mark2.py, except that the
    Mark2 MAIN module is taken from the local Mark2 v15 source build instead of
    from a Mark2 firmware container (the two are byte-identical).
    """
    P_f = decrypt(final27_raw)
    P_o = decrypt(official_raw)

    def egspan(pl):
        mods = modules(pl)
        m = [m for m in mods if m[0].startswith("eg")][0]
        return 0x20 + m[1], m[2], mods

    fs, fL, fmods = egspan(P_f)
    os_, oL, _ = egspan(P_o)
    mL = len(mark2_eg)
    assert fL == oL, "FINAL27 eg length differs from official"
    delta = mL - oL
    base_eg = P_f[fs:fs + fL]
    m_eg = mark2_eg
    o_eg = P_o[os_:os_ + oL]
    new_eg = bytearray(base_eg)
    changed = 0
    for i in range(fL):
        if m_eg[i] != o_eg[i]:
            new_eg[i] = m_eg[i]
            changed += 1
    new_eg = bytes(new_eg) + m_eg[fL:]
    body = bytearray(P_f[0x20:])
    bs = fs - 0x20
    body = body[:bs] + new_eg + body[bs + fL:]
    eg_off = [m for m in fmods if m[0].startswith("eg")][0][1]
    count = struct.unpack_from(">I", body, 0x20)[0]
    for i in range(count):
        e = 0x20 + 16 + i * 32
        name = body[e:e + 16].rstrip(b"\0").decode()
        off, ln = struct.unpack_from(">II", body, e + 16)
        if name.startswith("eg"):
            struct.pack_into(">I", body, e + 20, ln + delta)
        elif off > eg_off:
            struct.pack_into(">I", body, e + 16, off + delta)
    for _, start, length in fw.parse_table(memoryview(body)):
        struct.pack_into(">H", body, start + length - 2, binascii.crc_hqx(bytes(body[start:start + length - 2]), 0))
    struct.pack_into(">H", body, len(body) - fw.TRAILER, binascii.crc_hqx(bytes(body[:-fw.TRAILER]), 0))
    plain_out = rp.sign(bytes(body), K8) + P_f[20:0x20] + bytes(body)
    out = fw.decrypt(plain_out, *KEY)  # XOR is symmetric
    return out, changed, delta


def regenerate_inputs(official_raw, workdir):
    """Return (final27 container bytes, mark2 MAIN module bytes, official plain)."""
    final27 = apply_final27(official_raw)
    P_o = decrypt(official_raw)
    mark2_eg = build_mark2_eg(P_o, workdir)
    return final27, mark2_eg, P_o
