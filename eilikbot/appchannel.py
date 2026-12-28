"""The 0x50 app channel (face animations)."""
import struct
import sys

from eilikbot.control import control_check
from eilikbot.protocol import build_frame, transact


APP_BASE = 3030000000      # added by the firmware to (slot value >> 8)
APP_APPLY_FACE = 0x10      # apply only the face layer, not motion or sound


def app_check(x, a, b):
    return control_check(x, a, b)


APP_CENTER_E = 0x200   # the firmware's own default for the first 16-bit parameter (body input)
APP_CENTER_C = 0xFF    # the firmware's own default for the second one


def app_main_frame(x, a, b, flags=0x03, level=0, slot=None, p_e=APP_CENTER_E, p_c=APP_CENTER_C):
    """0x50 main command (sub-command 1), padded to the 42 bytes the firmware reads from.

    p_e drives the body servo. 0x200 is centre; sending 0 swings the body to its extreme.
    """
    payload = bytearray(35)
    payload[0] = 0x01
    payload[1:5] = struct.pack("<I", x)
    payload[5] = app_check(x, a, b)
    payload[6:8] = struct.pack("<H", p_e)       # frame offsets 12-13
    payload[8:10] = struct.pack("<H", p_c)      # frame offsets 14-15
    payload[10] = level                         # offset 16
    payload[11] = flags                         # offset 17
    if slot is not None:
        payload[12] = 1                         # offset 18: play the first slot
        payload[13:17] = struct.pack("<I", (slot << 8) | APP_APPLY_FACE)
    return build_frame(0x50, bytes(payload))


def app_handshake(port, a):
    payload = bytes([0x0F]) + struct.pack("<III", a, 0x0010D49B, 0)
    inst, data = transact(port, 0x50, payload)
    if inst != 0x50 or len(data) < 26 or data[0] != 0x8F:
        sys.exit("unexpected handshake reply: inst=0x%02x data=%s" % (inst, data.hex(" ")))
    return struct.unpack("<I", data[1:5])[0]
