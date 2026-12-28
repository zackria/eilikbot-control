"""Single robot operations over an open port."""
import struct
import time

from eilikbot.errors import ProtocolError
from eilikbot.joints import SERVO_LIMITS as LIMITS
from eilikbot.protocol import transact


def firmware_identity(data):
    """Decode the model/firmware fields observed in this robot's info reply."""
    if len(data) < 20:
        raise ProtocolError("device info reply is too short for firmware identity")
    return {"model": int.from_bytes(data[12:16], "little"),
            "firmware": int.from_bytes(data[16:20], "little")}


def current_positions(port):
    return parse_positions(transact(port, 0xA1)[1])


def parse_positions(data):
    """{servo ID: position} from a 0xA1 reply."""
    if len(data) != 13 or data[0] != 4:
        raise ProtocolError("invalid servo position reply")
    positions = {data[i]: struct.unpack("<H", data[i + 1:i + 3])[0]
                 for i in range(1, 13, 3)}
    if set(positions) != set(LIMITS):
        raise ProtocolError("missing or duplicate servo IDs in reply")
    return positions


def move_targets(port, targets, backend="direct"):
    if backend == "control":
        from eilikbot.control import ServoControl
        return ServoControl(port).connect().move(targets)
    return set_targets(port, targets)


def set_targets(port, targets, tolerance=15):
    """Send bounded targets and verify feedback. An ACK alone is not motion."""
    if not targets or len(targets) > 4:
        raise ValueError("provide one to four servo targets")
    for sid, pos in targets.items():
        if sid not in LIMITS or not LIMITS[sid][0] <= pos <= LIMITS[sid][1]:
            raise ValueError("servo target outside supported limits: %s=%s" % (sid, pos))
    initial = current_positions(port)
    if any(value == 0 for value in initial.values()):
        raise ProtocolError("zero servo feedback; power-cycle Eilik before movement")
    data = bytes([len(targets)]) + b"".join(struct.pack("<BH", sid, pos)
                                            for sid, pos in targets.items())
    _, reply = transact(port, 0xA2, data)
    if reply != b"\x01":
        raise ProtocolError("servo command rejected: %s" % reply.hex(" "))
    end = time.monotonic() + 1.5
    while True:
        actual = current_positions(port)
        if all(abs(actual[sid] - pos) <= tolerance for sid, pos in targets.items()):
            return actual
        if time.monotonic() >= end:
            raise ProtocolError("target not reached: requested %s, measured %s; "
                                "this firmware can acknowledge targets without actuating servos"
                                % (targets, actual))
        time.sleep(0.1)
