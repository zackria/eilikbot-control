#!/usr/bin/env python3
"""Flash an Eilik application image through the robot's USB bootloader.

Flash layout (GD32F303):
    0x08000000-0x0800CFFF  bootloader (never written by this tool)
    0x0800D000-0x0803EFFF  application (what update.bin and custom firmware replace)
    0x0803F000-0x0803FFFF  config page

Protocol, read from the EnergizeLab updater (frames as in eilik_cli.py):
    02 00 <i32 version>        application: reboot into the bootloader
    05 01 <u32 size> <u8 sum>  start transfer; sum = ~sum(file bytes) & 0xFF
    05 02 <i32 end> <chunk>    end = offset just past this chunk; no reply awaited
    05 03                      commit; success reply data is 03 01

The file on the wire is obfuscated (XOR 80 01 repeating), as vendor images are.

    flash.py check FILE          offline checks only, never opens the port
    flash.py status              ping and report application or bootloader
    flash.py boot                restart the application into the bootloader
    flash.py flash FILE --yes    erase the application and write FILE

The application cannot be read back over USB: flashing permanently discards
whatever is on the robot now.
"""
import argparse
import hashlib
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from eilikbot.errors import ProtocolError  # noqa: E402
from eilikbot.protocol import build_frame, read_frame  # noqa: E402
from eilikbot.transport import open_port  # noqa: E402

APP_BASE = 0x0800D000
APP_END = 0x0803F000
RAM_BASE, RAM_END = 0x20000000, 0x2000C000
CHUNK = 256  # what the vendor updater uses on macOS
BOOT_MODE = 0xFF


def xor(image: bytes) -> bytes:
    return bytes(v ^ (0x80 if i % 2 == 0 else 0x01) for i, v in enumerate(image))


def vector_problem(plain: bytes):
    """Return why `plain` is not a bootable application image, or None."""
    if len(plain) < 0x200:
        return "too short to hold a vector table"
    if len(plain) > APP_END - APP_BASE:
        return "too large: %d bytes, limit %d" % (len(plain), APP_END - APP_BASE)
    stack, reset = struct.unpack_from("<II", plain)
    if not RAM_BASE < stack <= RAM_END or stack % 4:
        return "initial stack pointer 0x%08x is not in RAM" % stack
    if not reset & 1 or not APP_BASE <= reset - 1 < APP_BASE + len(plain):
        return "reset vector 0x%08x is not inside the image at 0x%08x" % (reset, APP_BASE)
    return None


def load_image(path):
    """Return (wire bytes, plain bytes) from an obfuscated or a raw linked file."""
    data = Path(path).read_bytes()
    if vector_problem(xor(data)) is None:
        return data, xor(data)
    if vector_problem(data) is None:
        return xor(data), data
    raise ValueError("%s: %s" % (path, vector_problem(xor(data))))


def ping(port):
    port.reset_input_buffer()
    port.write(build_frame(0x01))
    inst, data = read_frame(port)
    if inst != 0x01 or len(data) < 25:
        raise ProtocolError("unexpected ping reply")
    model, firmware, boot = struct.unpack_from("<III", data, 12)
    return {"model": model, "firmware": firmware, "boot": boot,
            "bootloader": data[24] == BOOT_MODE}


def read_reply(port, inst, timeout):
    """Read a reply. The bootloader sends 00 as the checksum of its 05 replies."""
    if inst != 0x05:
        return read_frame(port, timeout)
    end, raw = time.monotonic() + timeout, bytearray()
    while time.monotonic() < end:
        raw.extend(port.read(1))
        start = raw.find(b"\xaa\xaa\xaa")
        if start < 0 or len(raw) < start + 5:
            continue
        length = struct.unpack_from("<H", raw, start + 3)[0]
        if not 4 <= length <= 64:
            raise ProtocolError("invalid reply length %d" % length)
        frame = bytes(raw[start:start + length + 3])
        if len(frame) == length + 3:
            if frame[-1] not in (0, (0xFF - sum(frame[3:-1])) & 0xFF):
                raise ProtocolError("bad checksum in reply " + frame.hex())
            return frame[5], frame[6:-1]
    raise ProtocolError("no reply or truncated reply from robot")


def request(port, inst, payload, want, tries, timeout):
    """Send a frame until a reply starting with `want` arrives."""
    last = "no reply"
    for _ in range(tries):
        port.reset_input_buffer()
        port.write(build_frame(inst, payload))
        try:
            got, data = read_reply(port, inst, timeout)
        except ProtocolError as error:
            last = str(error)
            continue
        if got == inst and data.startswith(want):
            return data
        last = "reply %02x %s" % (got, data.hex())
    raise ProtocolError("step %02x %s failed: %s" % (inst, payload[:1].hex(), last))


def transfer(port, wire, pause=0.01, progress=lambda done, total: None):
    info = struct.pack("<IB", len(wire), ~sum(wire) & 0xFF)
    request(port, 0x05, b"\x01" + info, b"\x01", tries=10, timeout=1.0)
    for start in range(0, len(wire), CHUNK):
        chunk = wire[start:start + CHUNK]
        end = start + len(chunk)
        port.reset_input_buffer()
        port.write(build_frame(0x05, b"\x02" + struct.pack("<i", end) + chunk))
        port.flush()
        time.sleep(pause)
        progress(end, len(wire))
    request(port, 0x05, b"\x03", b"\x03\x01", tries=1, timeout=5.0)


def cmd_check(args):
    wire, plain = load_image(args.file)
    stack, reset = struct.unpack_from("<II", plain)
    print("ok: %d bytes, stack 0x%08x, reset 0x%08x" % (len(plain), stack, reset))
    print("wire sha256 %s" % hashlib.sha256(wire).hexdigest())


def cmd_status(args):
    with open_port(args.port) as port:
        info = ping(port)
    print("model %(model)d, firmware %(firmware)d, boot %(boot)d" % info)
    print("running: %s" % ("bootloader" if info["bootloader"] else "application"))


def cmd_boot(args):
    """Ask the running application to restart into the bootloader."""
    with open_port(args.port) as port:
        info = ping(port)
        if info["bootloader"]:
            print("already in the bootloader")
            return
        try:
            request(port, 0x02, b"\x00" + struct.pack("<i", info["firmware"]), b"",
                    tries=3, timeout=1.0)
        except OSError:
            pass  # the robot can reset before its reply is read
    for _ in range(30):
        time.sleep(0.5)
        try:
            with open_port(args.port) as port:
                if ping(port)["bootloader"]:
                    print("in the bootloader")
                    return
        except (ProtocolError, OSError, SystemExit):
            pass  # the port disappears while the robot restarts
    raise ProtocolError("robot did not reach the bootloader")


def cmd_flash(args):
    wire, _ = load_image(args.file)
    if not args.yes:
        sys.exit("This erases the application on the robot and cannot be undone. Add --yes.")
    with open_port(args.port) as port:
        info = ping(port)
        if info["model"] != 103003:
            sys.exit("unexpected model %d" % info["model"])
        if not info["bootloader"]:
            sys.exit("The application is running. Switch the robot off and on with USB "
                     "plugged in until `flash.py status` reports the bootloader.")
        transfer(port, wire, progress=lambda done, total: print(
            "\r%3d%%" % (100 * done // total), end="", flush=True))
    print("\nwritten and accepted. Switch the robot off and on.")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("file")
    check.set_defaults(run=cmd_check)
    commands.add_parser("status").set_defaults(run=cmd_status)
    commands.add_parser("boot").set_defaults(run=cmd_boot)
    flash = commands.add_parser("flash")
    flash.add_argument("file")
    flash.add_argument("--yes", action="store_true")
    flash.set_defaults(run=cmd_flash)
    args = parser.parse_args()
    try:
        args.run(args)
    except (ProtocolError, ValueError, OSError) as error:
        sys.exit("error: %s" % error)


if __name__ == "__main__":
    main()
