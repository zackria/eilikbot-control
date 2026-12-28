#!/usr/bin/env python3
"""Move Eilik's four motors from the laptop, on stock firmware 13.

    from eilik_api import Eilik
    with Eilik() as robot:
        robot.move(head=1430, left=900, duration=0.5)
        robot.dance()
        robot.dance(music=SONG)     # our moves over the robot's own audio
        robot.play("6/07/05/02")    # stock routine: sound, face and motion
        robot.silence()             # cut it off

Command line:
    eilik_api.py dance [--bpm 100] [--loops 4] [--music [ID]]
    eilik_api.py play ID                  # a stock routine from the catalog
    eilik_api.py stop                     # cut off sound and routines
    eilik_api.py pose [--right N] [--left N] [--base N] [--head N] [--duration S]
    eilik_api.py read
"""
import argparse
import sys

from eilikbot.catalog import SONG
from eilikbot.errors import ProtocolError
from eilikbot.joints import IDS
from eilikbot.robot import Robot as Eilik


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port")
    commands = parser.add_subparsers(dest="command", required=True)
    dance = commands.add_parser("dance")
    dance.add_argument("--bpm", type=float, default=100)
    dance.add_argument("--loops", type=int, default=4)
    dance.add_argument("--music", nargs="?", const=SONG, help="stock audio to dance over")
    commands.add_parser("play").add_argument("id")
    commands.add_parser("stop")
    pose = commands.add_parser("pose")
    for joint in IDS:
        pose.add_argument("--" + joint, type=int)
    pose.add_argument("--duration", type=float, default=0.5)
    commands.add_parser("read")
    args = parser.parse_args()
    try:
        with Eilik(args.port) as robot:
            if args.command == "dance":
                try:
                    robot.dance(args.bpm, args.loops, args.music)
                except KeyboardInterrupt:
                    robot.silence()
            elif args.command == "play":
                robot.play(args.id)
            elif args.command == "stop":
                robot.silence()
            elif args.command == "pose":
                robot.move(args.duration, **{j: getattr(args, j) for j in IDS
                                             if getattr(args, j) is not None})
            else:
                print(robot.read())
    except (ProtocolError, OSError, ValueError) as err:
        sys.exit("error: %s" % err)


if __name__ == "__main__":
    main()
