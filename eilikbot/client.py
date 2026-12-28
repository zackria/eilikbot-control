"""The small Python API behind the command-line tool."""
from eilikbot.device import current_positions, move_targets
from eilikbot.display import hold_frame
from eilikbot.errors import ProtocolError
from eilikbot.font import fit_size, render_text
from eilikbot.protocol import transact
from eilikbot.screen import EMOTIONS, H, W, eyes, fb_to_canvas
from eilikbot.transport import open_port


class Robot:
    """Context-managed Python API. One connection; commands run sequentially."""

    def __init__(self, port=None, servo_backend="direct"):
        if servo_backend not in ("direct", "control"):
            raise ValueError("servo_backend must be direct or control")
        self.servo_backend = servo_backend
        self.port_name = port
        self.port = None

    def __enter__(self):
        self.port = open_port(self.port_name)
        return self

    def __exit__(self, *exc):
        self.port.close()
        self.port = None

    def positions(self):
        return current_positions(self.port)

    def move(self, targets):
        return move_targets(self.port, targets, self.servo_backend)

    def emote(self, name, seconds=3):
        if name not in EMOTIONS:
            raise ValueError("unknown emote: %s" % name)
        hold_frame(self.port, eyes(name), seconds)

    def text(self, text, seconds=3, size=None):
        hold_frame(self.port, render_text(text, size or fit_size(text), (W // 2, H // 2)), seconds)

    def screen(self):
        _, data = transact(self.port, 0xA3)
        if len(data) != 1025 or data[0] != 4:
            raise ProtocolError("invalid screen reply")
        return fb_to_canvas(data[1:])
