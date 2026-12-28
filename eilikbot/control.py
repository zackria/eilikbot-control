"""Firmware 0x60 servo channel. No flash writes or automatic 0x50 activation.

The current model-103003 firmware uses nine-byte servo records. The last byte
selects position mode; omitting it can yield an ACK without position control.
Acceptance does not guarantee motion; always verify feedback.
"""
import struct
import time

from eilikbot.errors import ProtocolError
from eilikbot.joints import SERVO_LIMITS as LIMITS
from eilikbot.protocol import build_frame, read_frame


def control_check(x, host, robot):
    """Match the Cortex-M uint32 multiply BEFORE its unsigned division."""
    for value in (x, host, robot):
        if not isinstance(value, int) or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError("control values must be unsigned 32-bit integers")
    if x == 0xFFFFFFFF:
        raise ValueError("control nonce must not wrap its divisor to zero")
    product = (host * robot) & 0xFFFFFFFF
    return (x * product + product // (x + 1) + x + host + robot) & 0xFF


def servo_records(targets, duration_ms=1000, rate=20):
    """Count plus nine-byte position records from the current vendor image.

    The older bundled image expected eight bytes and retained servo mode. The
    current parser explicitly reads the ninth byte and selects a different
    setter for mode 0. Position commands require mode 1.
    """
    if not targets or len(targets) > 4:
        raise ValueError("provide one to four servo targets")
    if not 0 <= duration_ms <= 65535 or not 1 <= rate <= 255:
        raise ValueError("invalid servo timing parameters")
    for sid, pos in targets.items():
        if sid not in LIMITS or not LIMITS[sid][0] <= pos <= LIMITS[sid][1]:
            raise ValueError("servo target outside supported limits: %s=%s" % (sid, pos))
    return bytes([len(targets)]) + b''.join(
        struct.pack('<BBHHBBB', sid, 1, pos, duration_ms, rate, rate, 1)
        for sid, pos in targets.items())


def decode_telemetry(payload):
    if len(payload) not in (25, 29) or payload[0] != 4:
        raise ProtocolError("invalid control servo telemetry")
    # The bundled image emits six-byte records, while the connected firmware
    # emits seven. Never infer the running protocol from the bundled image.
    record_size = (len(payload) - 1) // 4
    result = {}
    for offset in range(1, len(payload), record_size):
        sid, status, position, value = struct.unpack('<BBHH', payload[offset:offset+6])
        if sid not in LIMITS or sid in result:
            raise ProtocolError("invalid or duplicate control servo ID")
        result[sid] = {'position': position, 'status': status,
                       'value': value,
                       'extra': payload[offset+6] if record_size == 7 else None}
    return result


class ServoControl:
    def __init__(self, port, host=1):
        self.port = port
        self.host = host
        self.robot = None
        self.nonce = 0

    def request(self, cls, sub, payload=b'', timeout=2.0):
        self.nonce = self.nonce % 0xFFFFFFFE + 1
        check = control_check(self.nonce, self.host, self.robot or 0)
        data = struct.pack('<IBBB', self.nonce, check, cls, sub) + payload
        frame = build_frame(0x60, data)
        self.port.reset_input_buffer()
        if self.port.write(frame) != len(frame):
            raise ProtocolError("incomplete control write")
        inst, data = read_frame(self.port, timeout)
        if inst != 0x60 or len(data) < 7 or data[5:7] != bytes([cls, sub]):
            raise ProtocolError("unexpected control reply")
        # Handshake's reply check is built before the firmware changes its keys.
        if (cls, sub) != (0, 0):
            nonce = struct.unpack('<I', data[:4])[0]
            if data[4] != control_check(nonce, self.host, self.robot):
                raise ProtocolError("invalid control response check")
        return data[7:]

    def connect(self):
        # The first handshake can be consumed by the state transition to 0x11.
        # Retry only handshake, never an uncertain movement command.
        for attempt in range(2):
            try:
                payload = self.request(0, 0, struct.pack('<I', self.host))
                if len(payload) != 4:
                    raise ProtocolError("invalid control handshake")
                self.robot = struct.unpack('<I', payload)[0]
                # A read with a payload proves firmware accepted our check byte.
                self.telemetry()
                return self
            except ProtocolError:
                if attempt:
                    raise

    def telemetry(self):
        return decode_telemetry(self.request(1, 6))

    def positions(self):
        positions = {sid: value['position'] for sid, value in self.telemetry().items()}
        if any(value == 0 for value in positions.values()):
            raise ProtocolError("zero servo feedback; power-cycle Eilik before movement")
        return positions

    def move(self, targets, tolerance=10, timeout=2.0):
        payload = servo_records(targets)
        self.positions()  # Refuse movement when feedback is invalid.
        self.request(2, 2, payload)
        end = time.monotonic() + timeout
        while True:
            actual = self.positions()
            if all(abs(actual[sid] - pos) <= tolerance for sid, pos in targets.items()):
                return actual
            if time.monotonic() >= end:
                raise ProtocolError("control target not reached: requested %s, measured %s; "
                                    "enable and position mode were sent, but motion was not verified"
                                    % (targets, actual))
            time.sleep(.1)
