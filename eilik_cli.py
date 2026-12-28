#!/usr/bin/env python3
"""Command-line tool: eilik_cli.py <command>. Run with -h for the list."""
from eilikbot.cli import main
from eilikbot.client import Robot  # noqa: F401  (from eilik_cli import Robot)
from eilikbot.errors import ProtocolError  # noqa: F401

if __name__ == "__main__":
    main()
