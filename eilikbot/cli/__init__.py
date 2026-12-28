"""Talk to an Eilik robot over USB serial (macOS and Linux).

Each command module adds its own subcommands through register().
"""
import argparse
import struct

from eilikbot.cli import info, screen, servos
from eilikbot.errors import ProtocolError

COMMAND_GROUPS = (info, servos, screen)


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", help="serial port (auto-detected by default)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for group in COMMAND_GROUPS:
        group.register(sub)
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.fn(args)
    except (ProtocolError, OSError, ValueError, struct.error) as err:
        parser.exit(1, "error: %s\n" % err)
