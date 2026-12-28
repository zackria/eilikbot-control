"""A 5x7 pixel font for the screen, scaled by whole numbers."""
from eilikbot.screen import H, W

# Five columns per character from space to "~", one byte per column, top bit lowest.
GLYPHS = bytes.fromhex(
    "0000000000" "00005f0000" "0007000700" "147f147f14" "242a7f2a12" "2313086462" "3649552250"
    "0005030000" "001c224100" "0041221c00" "14083e0814" "08083e0808" "0050300000" "0808080808"
    "0060600000" "2010080402" "3e5149453e" "00427f4000" "4261514946" "2141454b31" "1814127f10"
    "2745454539" "3c4a494930" "0171090503" "3649494936" "064949291e" "0036360000" "0056360000"
    "0814224100" "1414141414" "0041221408" "0201510906" "324979413e" "7e1111117e" "7f49494936"
    "3e41414122" "7f4141221c" "7f49494941" "7f09090901" "3e4149497a" "7f0808087f" "00417f4100"
    "2040413f01" "7f08142241" "7f40404040" "7f020c027f" "7f0408107f" "3e4141413e" "7f09090906"
    "3e4151215e" "7f09192946" "4649494931" "01017f0101" "3f4040403f" "1f2040201f" "3f4038403f"
    "6314081463" "0708700807" "6151494543" "007f414100" "0204081020" "0041417f00" "0402010204"
    "4040404040" "0001020400" "2054545478" "7f48444438" "3844444420" "384444487f" "3854545418"
    "087e090102" "0c5252523e" "7f08040478" "00447d4000" "2040443d00" "7f10284400" "00417f4000"
    "7c04180478" "7c08040478" "3844444438" "7c14141408" "081414187c" "7c08040408" "4854545420"
    "043f444020" "3c4040207c" "1c2040201c" "3c4030403c" "4428102844" "0c5050503c" "4464544c44"
    "0008364100" "00007f0000" "0041360800" "1008081008")
MAX_SCALE = 5


def scale_for(size):
    """Pixel scale for a requested letter height."""
    return max(1, round(size / 8))


def text_width(text, size):
    return max(0, 6 * len(text) - 1) * scale_for(size)


def fit_size(text, limit=40):
    """The largest letter height that fits the screen, at least 8."""
    for scale in range(min(MAX_SCALE, scale_for(limit)), 0, -1):
        if text_width(text, scale * 8) <= W - 4:
            return scale * 8
    return 8


def render_text(text, size, pos, anchor="mm"):
    """A screen canvas with `text` centred on pos ("mm") or starting there ("lm")."""
    scale = scale_for(size)
    canvas = [[0] * W for _ in range(H)]
    left = pos[0] - (text_width(text, size) // 2 if anchor == "mm" else 0)
    top = pos[1] - 7 * scale // 2
    for index, char in enumerate(text):
        code = ord(char) if 32 <= ord(char) <= 126 else ord("?")
        columns = GLYPHS[5 * (code - 32):5 * (code - 31)]
        for column, bits in enumerate(columns):
            for row in range(7):
                if bits >> row & 1:
                    for y in range(top + row * scale, top + (row + 1) * scale):
                        x0 = left + (6 * index + column) * scale
                        for x in range(x0, x0 + scale):
                            if 0 <= x < W and 0 <= y < H:
                                canvas[y][x] = 1
    return canvas


def orient_test_canvas(n):
    """An F with n squares in the top-left corner and a line along the bottom."""
    canvas = render_text("F", 40, (70, 32))
    for i in range(n):
        for y in range(4, 10):
            canvas[y][4 + i * 9:10 + i * 9] = [1] * 6
    canvas[H - 1] = [1] * W
    return canvas
