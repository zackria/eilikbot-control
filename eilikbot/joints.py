"""The four motors: IDs, safe ranges and the target payload.

Joint values are servo units, not degrees. The arms MUST stay below about 1475:
above it they spin continuously (measured). They mirror each other:
    left   760 down ........ 1390 forward
    right  780 up .......... 1450 forward
"""
import struct

IDS = {"right": 1, "left": 2, "base": 3, "head": 4}
# The head stays in a narrow band and the base turns 200 units each way from home,
# so the face stays toward the audience. The base holds positions above BLIND even
# though its sensor cannot see them (timed on hardware); the arms spin there.
LIMITS = {"right": (300, 1450), "left": (300, 1450),
          "base": (1250, 1650), "head": (1390, 1500)}
BLIND = 1480  # readings from here up do not say where a joint really is
HOME = {"right": 1100, "left": 950, "base": 1450, "head": 1450}
# Ranges by servo ID for the low-level command-line tools, which verify feedback.
SERVO_LIMITS = {1: (1000, 1450), 2: (1000, 1450), 3: (1350, 1650), 4: (1300, 1700)}


def clamp(joint, value):
    if joint not in IDS:
        raise ValueError("unknown joint %r; use %s" % (joint, ", ".join(IDS)))
    low, high = LIMITS[joint]
    return int(min(high, max(low, round(value))))


def targets_payload(pose):
    return struct.pack("<B", len(pose)) + b"".join(
        struct.pack("<BH", IDS[joint], value) for joint, value in pose.items())
