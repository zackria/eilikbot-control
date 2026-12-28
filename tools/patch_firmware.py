#!/usr/bin/env python3
"""Build the current custom firmware: arm limit plus playback without motion.

    patch_firmware.py    writes firmware/patched-arm-limit-sound-release.bin

Adds to patch_arm_limit: command 0xA6 with a value of 2,000,000,000 + ID plays
that item's sound and face but leaves the motors to the host. Smaller values
behave as stock (sound, face and motion).

Also releases laptop control in standby. Stock firmware enters state 0x15 on any
laptop command and only leaves it when USB is unplugged, so the screen never turns
off. In standby the state is left once the laptop has been quiet for 2 s (the
firmware's own timeout) and the current item has finished. While the robot is on
it stays as stock: leaving would start the charging animation, which moves the
motors out of the pose the laptop set.

Also keeps laptop commands from interrupting start-up and shutdown. A read
command replaces the running animation, and power on/off only completes when
that animation ends, leaving the robot stuck with the button ignored.

And lets command 0x21 read the button, touch and servo records in RAM (see
eilikbot/live.py).
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_arm_limit  # noqa: E402
from flash import APP_BASE, vector_problem, xor  # noqa: E402
from patch_right_arm import ROOT, STOCK, STOCK_SHA256, branch, half  # noqa: E402

OUTPUT = ROOT / "firmware/patched-arm-limit-sound-release.bin"
CALL_SITE = 0x0802D008   # the 0xA6 handler's call to PLAY_ALL
PLAY_ALL = 0x08026464    # (player, id, 1, 0, [sp]=1): sound, face and motion
PLAY = 0x0802648E        # (player, id, 1, 0, [sp]: 1, skip sound, motion, third)


def call(at, to):
    """Thumb-2 BL: B.W with bit 14 of the second half set."""
    first, second = struct.unpack("<HH", branch(at, to))
    return struct.pack("<HH", first, second | 0x4000)


def trampoline(at):
    head = b"".join((
        struct.pack("<HH", 0xF8D4, 0xC006),      # ldr.w ip, [r4, #6]  (sent value)
        struct.pack("<HH", 0xF249, 0x4700),      # movw r7, #0x9400
        struct.pack("<HH", 0xF2C7, 0x7735),      # movt r7, #0x7735    (2e9)
        half(0x45BC),                            # cmp ip, r7
        half(0xD201),                            # bcs sound_only
    ))
    head += branch(at + len(head), PLAY_ALL)
    body = b"".join(map(half, (
        0xB580, 0xB084,                          # push {r7, lr}; sub sp, #16
        0x2701, 0x9700,                          # [sp]    = 1
        0x2700, 0x9701, 0x9703,                  # [sp+4]  = 0, [sp+12] = 0
        0x2701, 0x9702,                          # [sp+8]  = 1  skip motion
    )))
    body += call(at + len(head) + len(body), PLAY)
    body += half(0xB004) + half(0xBD80)          # add sp, #16; pop {r7, pc}
    return head + body
HOST_SITES = (0x08025F0A, 0x08025FF2)  # main loop: standby and normal mode
HOST_STATE = 0x08012C90  # (power struct): runs states 0x14 (USB) and 0x15 (laptop)
SET_STATE = 0x0802643C   # (state struct, state)


def release(at):
    """Stands in for HOST_STATE: in standby, leave state 0x15 once the laptop is quiet.

    r0 is the power struct: +0 mode, +0x20 USB power, +0x24 laptop active,
    +0x30 screen-off timer start, +0x34 screen-off pending.
    """
    code, fixups, labels = bytearray(), [], {}

    def emit(*halves):
        for value in halves:
            code.extend(half(value))

    def jump(opcode, label):  # 16-bit conditional branch to a label
        fixups.append((len(code), opcode, label))
        emit(0)

    emit(0xF890, 0x1024)                    # ldrb.w r1, [r0, #0x24]
    emit(0x2900)                            # cmp r1, #0
    jump(0xD100, "stock")                   # bne: laptop still talking
    emit(0x7801, 0x2900)                    # ldrb r1, [r0]; cmp r1, #0
    jump(0xD100, "stock")                   # bne: switched on, keep the pose
    emit(0xF644, 0x1164, 0xF2C2, 0x0100)    # r1 = 0x20004964  state struct
    emit(0x780A, 0x2A15)                    # ldrb r2, [r1]; cmp r2, #0x15
    jump(0xD100, "stock")                   # bne
    emit(0xF246, 0x6386, 0xF2C2, 0x0300)    # r3 = 0x20006686  item finished flag
    emit(0x781A, 0x2A00)                    # ldrb r2, [r3]; cmp r2, #0
    jump(0xD000, "stock")                   # beq: still playing
    emit(0xF890, 0x2020)                    # ldrb.w r2, [r0, #0x20]
    emit(0x2A00)                            # cmp r2, #0
    jump(0xD000, "unplugged")               # beq
    # On USB power: restart the 30 s screen-off timer, as plugging in does.
    emit(0xF640, 0x0200, 0xF2C2, 0x0200, 0x6812)  # r2 = millisecond clock
    emit(0x6302, 0x2201, 0xF880, 0x2034)    # [r0, #0x30] = r2; [r0, #0x34] = 1
    emit(0x4608, 0x2114)                    # mov r0, r1; movs r1, #0x14
    jump(0xE000, "set")                     # b
    labels["unplugged"] = len(code)
    emit(0x4608, 0x2100)                    # mov r0, r1; movs r1, #0
    labels["set"] = len(code)
    code.extend(branch(at + len(code), SET_STATE))
    labels["stock"] = len(code)
    code.extend(branch(at + len(code), HOST_STATE))
    for offset, opcode, label in fixups:
        code[offset:offset + 2] = half(opcode | (labels[label] - offset - 4) // 2)
    return bytes(code)
TAKEOVER_SITE = 0x0802487E  # player loop: loads the "laptop active" flag
TAKEOVER_LOAD = bytes.fromhex("90f82400")  # ldrb.w r0, [r0, #0x24]


def takeover_guard(at):
    """The flag, but 0 while starting up (mode 2) or shutting down (mode 4)."""
    return b"".join(map(half, (
        0x7801,                                  # ldrb r1, [r0]        mode
        0xF890, 0x0024,                          # ldrb.w r0, [r0, #0x24]
        0x2902, 0xD001,                          # cmp r1, #2; beq zero
        0x2904, 0xD100,                          # cmp r1, #4; bne done
        0x2000,                                  # zero: movs r0, #0
        0x4770,                                  # done: bx lr
    )))
SENSOR_SITE = 0x0802CE8A  # command 0x21: address = 0x0803F000 + requested offset
SENSOR_LOAD = bytes.fromhex("a3494218")  # ldr r1, =0x0803F000; adds r2, r0, r1


def sensor_read(at):
    """Two offsets read RAM; all others read flash from 0x0803F000 as before.

    0x800: the four button records. 0x900: the four servo records.
    """
    def ram_case(offset_low, address_low):  # if r0 == offset: r2 = 0x2000xxxx; return
        return (0xF640, offset_low, 0x4288, 0xD104,      # movw r1; cmp r0, r1; bne next
                address_low[0], address_low[1], 0xF2C2, 0x0200, 0x4770)

    return b"".join(map(half, (
        *ram_case(0x0100, (0xF243, 0x524C)),     # 0x800 -> 0x2000354C
        *ram_case(0x1100, (0xF240, 0x128E)),     # 0x900 -> 0x2000018E
        0xF24F, 0x0100, 0xF6C0, 0x0103,          # r1 = 0x0803F000
        0x1842, 0x4770,                          # adds r2, r0, r1; bx lr
    )))


def build(plain):
    image = bytearray(patch_arm_limit.build(plain))
    offset = CALL_SITE - APP_BASE
    if image[offset:offset + 4] != call(CALL_SITE, PLAY_ALL):
        raise ValueError("unexpected code at 0x%08x" % CALL_SITE)
    at = APP_BASE + len(image)
    image.extend(trampoline(at))
    image.extend(b"\x00" * (-len(image) % 4))
    image[offset:offset + 4] = call(CALL_SITE, at)

    at = APP_BASE + len(image)
    image.extend(release(at))
    image.extend(b"\x00" * (-len(image) % 4))
    for site in HOST_SITES:
        offset = site - APP_BASE
        if image[offset:offset + 4] != call(site, HOST_STATE):
            raise ValueError("unexpected code at 0x%08x" % site)
        image[offset:offset + 4] = call(site, at)

    at = APP_BASE + len(image)
    image.extend(takeover_guard(at))
    image.extend(b"\x00" * (-len(image) % 4))
    offset = TAKEOVER_SITE - APP_BASE
    if image[offset:offset + 4] != TAKEOVER_LOAD:
        raise ValueError("unexpected code at 0x%08x" % TAKEOVER_SITE)
    image[offset:offset + 4] = call(TAKEOVER_SITE, at)

    at = APP_BASE + len(image)
    image.extend(sensor_read(at))
    image.extend(b"\x00" * (-len(image) % 4))
    offset = SENSOR_SITE - APP_BASE
    if image[offset:offset + 4] != SENSOR_LOAD:
        raise ValueError("unexpected code at 0x%08x" % SENSOR_SITE)
    image[offset:offset + 4] = call(SENSOR_SITE, at)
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
