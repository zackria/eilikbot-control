#!/usr/bin/env python3
"""Build a stock image that never powers the right arm (servo 1).

The servo bus task builds its packets in a loop with r0 = servo index (ID - 1).
For index 0 the patched image sends torque enable = 0 and no position targets.
Everything else is the stock firmware 13 server image.

    patch_right_arm.py        writes firmware/patched-right-arm-off.bin
    patch_right_arm.py --all  writes firmware/patched-all-limp.bin (every servo
                              unpowered, for measuring sensors by hand)
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flash import APP_BASE, vector_problem, xor  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STOCK = ROOT / "firmware/stock-server-4139a14c.bin"
STOCK_SHA256 = "4139a14cd3587986e797f1830d3847ac5cba140d21732e926198f2646660a3d7"
OUTPUT = ROOT / "firmware/patched-right-arm-off.bin"

LDRB_ENABLE = 0x7F89  # ldrb r1, [r1, #0x1e]
MOVS_R2_2 = 0x2202
# address of the ldrb: ("enable", None) or ("target", address for a skipped servo)
SITES = {
    0x0803005E: ("enable", None),
    0x080303C6: ("enable", None),
    0x08030460: ("target", 0x080304D0),
    0x0803057E: ("target", 0x080305FE),
}


def branch(at, to):
    """Thumb-2 B.W (encoding T4) located at `at`, jumping to `to`."""
    offset = to - (at + 4)
    assert -(1 << 24) <= offset < (1 << 24) and not offset & 1
    s = (offset >> 24) & 1
    j1 = 1 - ((offset >> 23) & 1) ^ s
    j2 = 1 - ((offset >> 22) & 1) ^ s
    return struct.pack("<HH", 0xF000 | s << 10 | (offset >> 12) & 0x3FF,
                       0x9000 | j1 << 13 | j2 << 11 | (offset >> 1) & 0x7FF)


def compare_branch(at, to, register, nonzero=False):
    """CBZ / CBNZ."""
    offset = to - (at + 4)
    assert 0 <= offset <= 126 and not offset & 1
    imm = offset >> 1
    base = 0xB900 if nonzero else 0xB100
    return struct.pack("<H", base | (imm >> 5) << 9 | (imm & 31) << 3 | register)


def half(value):
    return struct.pack("<H", value)


def trampoline(at, site, kind, skip, every=False):
    back = site + 4
    if every:
        if kind == "enable":
            return half(0x2100) + half(MOVS_R2_2) + branch(at + 4, back)
        return branch(at, skip)
    if kind == "enable":
        # ldrb; if servo 0, force 0; movs r2, #2; return
        return (half(LDRB_ENABLE)
                + compare_branch(at + 2, at + 6, 0, nonzero=True)
                + half(0x2100)                      # movs r1, #0
                + half(MOVS_R2_2)
                + branch(at + 8, back))
    # if servo 0 or not enabled, skip the target record
    skip_at = at + 10
    return (compare_branch(at, skip_at, 0)
            + half(LDRB_ENABLE)
            + compare_branch(at + 4, skip_at, 1)
            + branch(at + 6, back)
            + branch(skip_at, skip))


def build(plain, every=False):
    image = bytearray(plain)
    image.extend(b"\x00" * (-len(image) % 4))
    for site, (kind, skip) in SITES.items():
        offset = site - APP_BASE
        first, second = struct.unpack_from("<HH", image, offset)
        expected_second = (MOVS_R2_2 if kind == "enable" else
                           struct.unpack("<H", compare_branch(site + 2, skip, 1))[0])
        if (first, second) != (LDRB_ENABLE, expected_second):
            raise ValueError("unexpected code at 0x%08x: %04x %04x" % (site, first, second))
        at = APP_BASE + len(image)
        image.extend(trampoline(at, site, kind, skip, every))
        image.extend(b"\x00" * (-len(image) % 4))
        image[offset:offset + 4] = branch(site, at)
    assert vector_problem(bytes(image)) is None
    return bytes(image)


def main():
    wire = STOCK.read_bytes()
    if hashlib.sha256(wire).hexdigest() != STOCK_SHA256:
        sys.exit("error: stock image differs from the one these addresses came from")
    every = sys.argv[1:] == ["--all"]
    output = ROOT / "firmware/patched-all-limp.bin" if every else OUTPUT
    patched = xor(build(xor(wire), every))
    output.write_bytes(patched)
    print("wrote %s, %d bytes, sha256 %s"
          % (output, len(patched), hashlib.sha256(patched).hexdigest()))


if __name__ == "__main__":
    main()
