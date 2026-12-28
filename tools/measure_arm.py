#!/usr/bin/env python3
"""Record what an arm's sensor reports while you move it by hand.

    measure_arm.py          right arm (needs the right arm unpowered)
    measure_arm.py left     left arm (needs patched-all-limp.bin)

Needs the patched firmware (right arm unpowered). Read-only: sends no targets.
Results go to diagnostics/arm-measure[-left].txt.
"""
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eilikbot.device import current_positions  # noqa: E402
from eilikbot.transport import open_port  # noqa: E402

POSES = [
    ("down", "Point the {side} arm straight DOWN, and hold it"),
    ("forward", "Point the {side} arm straight FORWARD, and hold it"),
    ("up", "Point the {side} arm straight UP, and hold it"),
    ("back", "Point the {side} arm straight BACK, and hold it (skip if it will not go)"),
]


def sample(port, seconds, log, label, servo, show=False):
    values, end = [], time.time() + seconds
    while time.time() < end:
        positions = current_positions(port)
        values.append(positions[servo])
        log.write("%s %.2f %s\n" % (label, time.time(), " ".join(
            "%d=%d" % item for item in sorted(positions.items()))))
        if show:
            print("\r  motor 1 (spinning arm) %4d    motor 2 (other arm) %4d   "
                  % (positions[1], positions[2]), end="", flush=True)
        time.sleep(0.1)
    return values


def main():
    side = "left" if sys.argv[1:] == ["left"] else "right"
    servo = 2 if side == "left" else 1
    path = ROOT / ("diagnostics/arm-measure%s.txt" % ("-left" if side == "left" else ""))
    with open_port(None) as port, path.open("w") as log:
        print("Turn the arm gently. Do not force it past a stop.")
        if side == "left":
            print("Turn the arm that did NOT spin. The motor 2 number must change.\n")
        for label, text in POSES:
            if input(text.format(side=side) + ", then press Enter (s = skip): ").strip() == "s":
                continue
            values = sample(port, 2, log, label, servo)
            now = current_positions(port)
            print("  motor 1 (spinning arm) %d, motor 2 (other arm) %d" % (now[1], now[2]))
            print("  reading %d (range %d-%d)" % (
                statistics.median(values), min(values), max(values)))
        input("\nLast: turn the %s arm slowly one way as far as it goes, then back,"
              " over 20 seconds. Press Enter to start: " % side)
        sample(port, 20, log, "sweep", servo, show=True)
    print("\nsaved to", path)


if __name__ == "__main__":
    main()
