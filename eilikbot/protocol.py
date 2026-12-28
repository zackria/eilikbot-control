"""The wire format: frames in and out. Works with any object that has read/write."""
import struct
import time

from eilikbot.errors import ProtocolError


HEADER = b"\xaa\xaa\xaa"
APP_HEADER = b"\xff\xff"   # replies on the 0x50 app channel use FF FF instead of AA AA AA


def checksum(body: bytes) -> int:
    return (0xFF - sum(body)) & 0xFF


def build_frame(inst: int, data: bytes = b"") -> bytes:
    body = struct.pack("<HB", len(data) + 4, inst) + data
    return HEADER + body + bytes([checksum(body)])


def read_exact(port, n, timeout=2.0) -> bytes:
    buf, end = b"", time.time() + timeout
    while len(buf) < n and time.time() < end:
        buf += port.read(n - len(buf))
    return buf


def read_frame(port, timeout=2.0):
    """Read exactly one reply; both firmware headers use total size = length + 3.

    Read only the bytes needed so a following reply remains in the serial buffer.
    """
    end = time.monotonic() + timeout

    def exact(count):
        result = bytearray()
        while len(result) < count and time.monotonic() < end:
            result.extend(port.read(count - len(result)))
        if len(result) != count:
            raise ProtocolError("no reply or truncated reply from robot")
        return bytes(result)

    window = b""
    while True:
        window = (window + exact(1))[-3:]
        if window.endswith(HEADER):
            header = HEADER
            break
        if window.endswith(APP_HEADER):
            header = APP_HEADER
            break
    size = exact(2)
    length = struct.unpack("<H", size)[0]
    # FF FF replies count an extra byte in length, despite their shorter header.
    minimum = 4 if header == HEADER else 3
    if not minimum <= length <= 8192:
        raise ProtocolError("invalid reply length %d" % length)
    rest = exact(length + 3 - len(header) - 2)
    body = size + rest
    if checksum(body[:-1]) != body[-1]:
        raise ProtocolError("bad checksum in reply")
    return rest[0], rest[1:-1]


def transact(port, inst, data=b""):
    port.reset_input_buffer()
    frame = build_frame(inst, data)
    if port.write(frame) != len(frame):
        raise ProtocolError("incomplete write to robot")
    reply_inst, reply = read_frame(port)
    if reply_inst != inst:
        raise ProtocolError("expected instruction 0x%02x, received 0x%02x" % (inst, reply_inst))
    return reply_inst, reply
