"""Commands that only read: ports, identity, config, servos, diagnostics, catalog."""
import json
import struct
import sys
from datetime import datetime, timezone

from eilikbot.catalog import CATALOG, CATALOG_KINDS, catalog_identity
from eilikbot.control import ServoControl
from eilikbot.device import current_positions, firmware_identity
from eilikbot.errors import ProtocolError
from eilikbot.protocol import build_frame, read_exact, read_frame, transact
from eilikbot.transport import PID, VID, list_ports, open_port


def cmd_ports(_):
    for device, vid, pid in list_ports():
        mark = "  <-- Eilik" if (vid, pid) == (VID, PID) else ""
        print("%-32s %04x:%04x%s" % (device, vid or 0, pid or 0, mark))


def cmd_info(args):
    with open_port(args.port) as port:
        port.reset_input_buffer()
        port.write(build_frame(0x01))
        inst, data = read_frame(port)
    print("instruction: 0x%02x" % inst)
    print("data (%d bytes): %s" % (len(data), data.hex(" ")))
    print("ascii: %s" % "".join(chr(b) if 32 <= b < 127 else "." for b in data))
    identity = firmware_identity(data)
    print("model: %(model)d; firmware: %(firmware)d" % identity)
    bundled = catalog_identity(CATALOG)
    if bundled is not None and identity != bundled:
        print("bundled catalog identifies model %(model)d, firmware %(firmware)d; "
              "its static firmware analysis may not apply to this robot" % bundled)


def cmd_config(args):
    with open_port(args.port) as port:
        port.reset_input_buffer()
        port.write(build_frame(0x20))
        raw = read_exact(port, 0x800)
    if len(raw) != 0x800:
        sys.exit("expected 2048 bytes, got %d" % len(raw))
    if args.out:
        with open(args.out, "wb") as f:
            f.write(raw)
        print("wrote %s" % args.out)
    for off in range(0, len(raw), 16):
        chunk = raw[off:off + 16]
        print("%04x  %-47s  %s" % (off, chunk.hex(" "),
              "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)))


def cmd_handshake(args):
    """0x50 sub-command 0x0F: send a host value, read back the robot's value and IDs."""
    a = args.value
    payload = bytes([0x0F]) + struct.pack("<III", a, 0x0010D49B, 0)
    with open_port(args.port) as port:
        port.reset_input_buffer()
        port.write(build_frame(0x50, payload))
        inst, data = read_frame(port)
    if inst != 0x50 or len(data) < 26 or data[0] != 0x8F:
        sys.exit("unexpected handshake reply: inst=0x%02x data=%s" % (inst, data.hex(" ")))
    body = data[1:]
    print("host value a     : 0x%08x" % a)
    print("robot value b    : 0x%08x" % struct.unpack("<I", body[0:4])[0])
    print("mode byte        : %d" % body[4])
    print("chip id (12 B)   : %s" % body[5:17].hex(" "))
    print("version A / B    : %s / %s" % (body[17:21].hex(" "), body[21:25].hex(" ")))


def cmd_servos(args):
    """Read current servo positions (0xA1, read-only)."""
    with open_port(args.port) as port:
        port.reset_input_buffer()
        port.write(build_frame(0xA1))
        inst, data = read_frame(port)
    print("instruction: 0x%02x" % inst)
    print("data (%d bytes): %s" % (len(data), data.hex(" ")))
    # status byte, then <motor, pos_lo, pos_hi> triples (layout per the PyEilik write-up)
    for i in range(1, len(data) - 2, 3):
        motor, pos = data[i], struct.unpack("<H", data[i + 1:i + 3])[0]
        print("motor %d: %d" % (motor, pos))


def cmd_servo_diagnose(args):
    """Collect identity and feedback; advanced channel checks are opt-in."""
    report = {"captured_at": datetime.now(timezone.utc).isoformat(),
              "servo_targets_sent": False, "movement_verified": False}
    with open_port(args.port) as port:
        _, info = transact(port, 1)
        report["device"] = firmware_identity(info)
        report["device_info_hex"] = info.hex(" ")
        report["bundled_catalog"] = catalog_identity(args.file)
        report["firmware_matches_catalog"] = (
            report["device"] == report["bundled_catalog"]
            if report["bundled_catalog"] is not None else None)
        report["positions"] = current_positions(port)
        report["zero_feedback"] = any(pos == 0 for pos in report["positions"].values())
        if args.control:
            control = ServoControl(port).connect()
            report["control_telemetry"] = control.telemetry()
        if args.legacy:
            _, data = transact(port, 0x61, bytes.fromhex("e4 c6 f1 ca 83 ff"))
            if len(data) != 6 or data[-1] != 0xFF:
                raise ProtocolError("invalid legacy heartbeat reply")
            report["legacy_heartbeat_hex"] = data.hex(" ")
    result = json.dumps(report, indent=2)
    if args.out:
        with open(args.out, "w") as destination:
            destination.write(result + "\n")
    print(result)


def cmd_catalog(args):
    """List the animation IDs bundled with the EnergizeLab app (read-only, no robot needed)."""
    try:
        with open(args.file) as f:
            ids = sorted(json.load(f)["resource"])
    except OSError as err:
        sys.exit("cannot read catalog: %s" % err)
    if args.prefix:
        ids = [i for i in ids if i.startswith(args.prefix)]
        print("\n".join(ids))
        print("%d ids" % len(ids), file=sys.stderr)
        return
    groups = {}
    for i in ids:
        groups.setdefault(i.split("/")[0], {}).setdefault(i.split("/")[1], 0)
        groups[i.split("/")[0]][i.split("/")[1]] += 1
    for kind in sorted(groups):
        total = sum(groups[kind].values())
        print("%s  %s  %d ids" % (kind, CATALOG_KINDS.get(kind, "?"), total))
        print("   " + "  ".join("%s/%s:%d" % (kind, g, n) for g, n in sorted(groups[kind].items())))
    print("\nlist one group with: ./eilik catalog --prefix e/4/")


def register(sub):
    sub.add_parser("ports").set_defaults(fn=cmd_ports)
    sub.add_parser("info").set_defaults(fn=cmd_info)
    c = sub.add_parser("config")
    c.add_argument("--out")
    c.set_defaults(fn=cmd_config)
    h = sub.add_parser("handshake")
    h.add_argument("--value", type=lambda x: int(x, 0), default=0x12345678)
    h.set_defaults(fn=cmd_handshake)
    sub.add_parser("servos").set_defaults(fn=cmd_servos)
    d = sub.add_parser("servo-diagnose", help="read identity and servo feedback without movement")
    d.add_argument("--control", action="store_true",
                   help="also read extended 0x60 telemetry; changes control state")
    d.add_argument("--legacy", action="store_true", help="also check the documented 0x61 heartbeat")
    d.add_argument("--file", default=CATALOG, help="bundled firmware catalog to compare")
    d.add_argument("--out", help="save the diagnostic JSON")
    d.set_defaults(fn=cmd_servo_diagnose)
    k = sub.add_parser("catalog")
    k.add_argument("--prefix", help="list ids starting with this, e.g. e/4/")
    k.add_argument("--file", default=CATALOG)
    k.set_defaults(fn=cmd_catalog)
