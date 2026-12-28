"""The 128x64 screen as data: orientation, conversion and faces. No I/O with the robot."""
from pathlib import Path


W, H = 128, 64
# Orientation of the screen. The right transform differs from what PyEilik's notes say, so it is
# chosen with `./eilik orient` and stored in the file .orientation next to this script.
ORIENTS = ["none", "flipx", "flipy", "rot180"]
ORIENT_FILE = str(Path(__file__).resolve().parent.parent / ".orientation")


def load_orient():
    try:
        with open(ORIENT_FILE) as f:
            name = f.read().strip()
        return name if name in ORIENTS else "none"
    except OSError:
        return "none"


ORIENT = load_orient()


def orient_xy(x, y, name=None):
    return {"none": (x, y), "flipx": (W - 1 - x, y), "flipy": (x, H - 1 - y),
            "rot180": (W - 1 - x, H - 1 - y)}[name or ORIENT]


def fb_to_canvas(fb):
    # pixel(x,y) = (fb[(y//8)*128 + x] >> (y%8)) & 1, least significant bit at the top.
    def px(x, y):
        x, y = orient_xy(x, y)
        return (fb[(y // 8) * W + x] >> (y % 8)) & 1
    return [[px(x, y) for x in range(W)] for y in range(H)]


def canvas_to_fb(c, name=None):
    fb = bytearray(W * H // 8)
    for y in range(H):
        for x in range(W):
            if c[y][x]:
                xx, yy = orient_xy(x, y, name)
                fb[(yy // 8) * W + xx] |= 1 << (yy % 8)
    return bytes(fb)


def render(c):
    chars = {(0, 0): " ", (1, 0): "▀", (0, 1): "▄", (1, 1): "█"}
    return "\n".join("".join(chars[(c[y][x], c[y + 1][x])] for x in range(W))
                     for y in range(0, H, 2))


def eyes(shape):
    c = [[0] * W for _ in range(H)]
    for cx, left in ((38, True), (90, False)):
        for y in range(H):
            for x in range(W):
                dx, dy = x - cx, y - 32
                outer = (cx + 16 - x) if left else (x - (cx - 16))   # 0 at inner edge, 32 at outer
                if shape == "neutral":
                    on = (dx / 16) ** 2 + (dy / 20) ** 2 <= 1
                elif shape == "happy":
                    on = (dx / 16) ** 2 + ((y - 38) / 18) ** 2 <= 1 and not (dx / 16) ** 2 + ((y - 48) / 18) ** 2 <= 1
                elif shape == "sad":
                    on = (dx / 16) ** 2 + (dy / 20) ** 2 <= 1 and y >= 12 + outer * 0.5
                elif shape == "angry":
                    on = (dx / 16) ** 2 + (dy / 20) ** 2 <= 1 and y >= 12 + (32 - outer) * 0.5
                elif shape == "surprised":
                    on = (dx / 20) ** 2 + (dy / 24) ** 2 <= 1 and not (dx / 6) ** 2 + (dy / 8) ** 2 <= 1
                elif shape == "sleepy":
                    on = abs(dx) <= 16 and 34 <= y <= 38
                elif shape == "blink":
                    on = abs(dx) <= 16 and 31 <= y <= 33
                else:
                    on = False
                if on:
                    c[y][x] = 1
    return c


EMOTIONS = ["neutral", "happy", "sad", "angry", "surprised", "sleepy", "blink"]
EMOTE_NOTES = {
    "neutral": "round open eyes",
    "happy": "eyes curved upward, smiling",
    "sad": "eyelids slanting down at the outer corners",
    "angry": "eyelids slanting down toward the middle",
    "surprised": "large ring-shaped eyes",
    "sleepy": "thin horizontal bars",
    "blink": "thin lines, used between other faces",
}
