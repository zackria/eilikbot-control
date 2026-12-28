"""How a Robot reaches hardware: request(instruction, data) returns the reply data.

UsbLink is the real robot. DemoLink answers like one, so everything above it can
run and be tested without hardware.
"""
import struct
import threading

from eilikbot.joints import HOME, IDS
from eilikbot.protocol import build_frame, read_exact, transact
from eilikbot.transport import open_port

# The panel reads sensors on a second connection while an action runs, so only
# one request and its reply may be on the wire at a time.
WIRE = threading.Lock()


class UsbLink:
    def __init__(self, port_name=None):
        self.port = open_port(port_name)

    def request(self, instruction, data=b""):
        with WIRE:
            return transact(self.port, instruction, data)[1]

    def read_memory(self, offset, length):
        """Command 0x21. Its reply is the bytes alone, with no frame around them."""
        with WIRE:
            self.port.reset_input_buffer()
            self.port.write(build_frame(0x21, struct.pack("<HH", offset, length)))
            return read_exact(self.port, length)

    def close(self):
        self.port.close()


class DemoLink:
    def __init__(self, port_name=None, pose=None, log=None):
        self.pose = {IDS[j]: v for j, v in HOME.items()} if pose is None else pose
        self.log = [] if log is None else log

    def request(self, instruction, data=b""):
        self.log.append((instruction, bytes(data)))
        if instruction == 0xA1:
            return b"\x04" + b"".join(struct.pack("<BH", i, v) for i, v in self.pose.items())
        if instruction == 0xA2:
            self.pose.update(struct.unpack_from("<BH", data, 1 + 3 * n) for n in range(data[0]))
        return b"\x01"

    def read_memory(self, offset, length):
        """The pretend pose, and sensor records with nothing touched."""
        if offset == 0x900:
            return b"".join(bytes(6) + struct.pack("<H", self.pose[n]) + bytes(30) for n in (1, 2, 3, 4))
        return b"".join(bytes([n]) + bytes(31) for n in (1, 2, 3, 4))

    def close(self):
        pass
