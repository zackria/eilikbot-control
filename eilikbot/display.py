"""Putting pictures on the robot's screen."""
import time

from eilikbot.errors import ProtocolError
from eilikbot.protocol import transact
from eilikbot.screen import canvas_to_fb


def show(port, canvas, orient=None):
    inst, data = transact(port, 0xA4, canvas_to_fb(canvas, orient))
    if not data or data[0] != 0x01:
        raise ProtocolError("unexpected display reply %s" % data.hex(" "))


def hold_frame(port, canvas, seconds, orient=None, interval=0.04):
    """Show a frame and keep rewriting it, so the robot's own redraws do not replace it."""
    end = time.time() + seconds
    show(port, canvas, orient)
    while time.time() < end:
        time.sleep(interval)
        show(port, canvas, orient)
