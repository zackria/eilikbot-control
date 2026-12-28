#!/usr/bin/env python3
"""Build a stock image that never sends either arm a position above 1450.

The arm servos spin continuously when asked for more than about 1475. The clamp
sits where the servo bus task copies the target (+0x10) into its packets, so it
covers stock animations and host commands alike. Head and base are unchanged.

    patch_arm_limit.py    writes firmware/patched-arm-limit.bin
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flash import APP_BASE, vector_problem, xor  # noqa: E402
from patch_right_arm import ROOT, STOCK, STOCK_SHA256, branch, half  # noqa: E402

OUTPUT = ROOT / "firmware/patched-arm-limit.bin"
LIMIT = 1450
NOP = 0xBF00


def clamp_arm(value, scratch):
    """if servo index (r0) <= 1 and value > LIMIT: value = LIMIT"""
    movw = struct.pack("<HH", 0xF240 | (LIMIT >> 11 & 1) << 10 | LIMIT >> 12,
                       (LIMIT >> 8 & 7) << 12 | scratch << 8 | LIMIT & 0xFF)
    return (half(0x2801)                                # cmp r0, #1
            + half(0xD804)                              # bhi past the clamp
            + movw
            + half(0x4280 | scratch << 3 | value)       # cmp value, scratch
            + half(0xBF88)                              # it hi
            + half(0x4600 | scratch << 3 | value))      # movhi value, scratch


def load_position(register):
    return half(0x8A00 | 1 << 3 | register)             # ldrh register, [r1, #0x10]


# address: (original bytes, replacement code given the original bytes)
SITES = {
    # low byte, mode 0: ldrb r1,[r1,#0x10] ; add.w r2,r4,r4,lsl #1
    0x080304A0: ("097c04eb4402", lambda old: load_position(1) + clamp_arm(1, 2)
                 + half(0xB2C9) + old[2:]),
    # high byte, mode 0: ldrh r1,[r1,#0x10] ; asrs r1,r1,#8
    0x080304BE: ("098a0912", lambda old: old[:2] + clamp_arm(1, 2) + old[2:]),
    # low byte, mode 1: ldrb r2,[r1,#0x10] ; rsb r1,r4,r4,lsl #3
    0x080305A6: ("0a7cc4ebc401", lambda old: load_position(2) + clamp_arm(2, 1)
                 + half(0xB2D2) + old[2:]),
    # high byte, mode 1: ldrh r1,[r1,#0x10] ; asrs r2,r1,#8
    0x080305BE: ("098a0a12", lambda old: old[:2] + clamp_arm(1, 2) + old[2:]),
}


def build(plain):
    image = bytearray(plain)
    image.extend(b"\x00" * (-len(image) % 4))
    for site, (expected, replacement) in SITES.items():
        offset = site - APP_BASE
        old = bytes.fromhex(expected)
        if image[offset:offset + len(old)] != old:
            raise ValueError("unexpected code at 0x%08x: %s"
                             % (site, image[offset:offset + len(old)].hex()))
        at = APP_BASE + len(image)
        code = replacement(old)
        image.extend(code + branch(at + len(code), site + len(old)))
        image.extend(b"\x00" * (-len(image) % 4))
        image[offset:offset + len(old)] = branch(site, at) + half(NOP) * ((len(old) - 4) // 2)
    assert vector_problem(bytes(image)) is None
    return bytes(image)


def main():
    wire = STOCK.read_bytes()
    if hashlib.sha256(wire).hexdigest() != STOCK_SHA256:
        sys.exit("error: stock image differs from the one these addresses came from")
    patched = xor(build(xor(wire)))
    OUTPUT.write_bytes(patched)
    print("wrote %s, %d bytes, sha256 %s"
          % (OUTPUT, len(patched), hashlib.sha256(patched).hexdigest()))


if __name__ == "__main__":
    main()
