"""Movement as pure data and maths: easing, the dance and the gestures."""
import math

from eilikbot.joints import HOME, clamp

PHRASE = 8  # beats

# Each step: seconds, then the joints that change. A step with none is a pause.
GESTURES = {
    "wave": [(0.5, {"right": 1450, "head": 1420})]
            + [(0.25, {"right": 1150}), (0.25, {"right": 1450})] * 3,
    "cheer": [(0.4, {"left": 1390, "right": 1450}), (0.3, {"left": 600, "right": 800})] * 3,
    "no": [(0.25, {"head": 1400}), (0.25, {"head": 1500})] * 3,
    "look": [(0.7, {"head": 1395, "base": 1420}), (0.5, {}),
             (1.1, {"head": 1500, "base": 1480}), (0.5, {})],
    "hug": [(0.8, {"left": 1390, "right": 1450}), (1.5, {}), (0.6, {"left": 500, "right": 600})],
    "twist": [(0.45, {"base": 1400, "head": 1495, "left": 1300, "right": 700}),
              (0.45, {"base": 1495, "head": 1400, "left": 600, "right": 1400})] * 3,
}


def ease(fraction):
    fraction = min(1.0, max(0.0, fraction))
    return fraction * fraction * (3 - 2 * fraction)


def choreography(beats, total):
    """The dance pose `beats` into a dance lasting `total` beats.

    Every joint follows one continuous curve, so there are no stops or jumps.
    It fades in from HOME and back out over two beats.
    """
    size = ease(beats / 2) * ease((total - beats) / 2)
    sway = math.sin(2 * math.pi * beats / 4)          # once every 4 beats
    # The arms drift between moving together and taking turns.
    offset = math.pi * (1 - math.cos(2 * math.pi * beats / (2 * PHRASE))) / 2
    swing = {"left": math.sin(2 * math.pi * beats / 4),
             "right": math.sin(2 * math.pi * beats / 4 + offset),
             "base": sway, "head": -sway}             # head turns against the body
    reach = {"left": 300, "right": 300, "base": 40, "head": 40}
    return {joint: clamp(joint, HOME[joint] + size * reach[joint] * swing[joint])
            for joint in HOME}


def interpolate(start, end, fraction):
    """Ease-in-out between two poses; fraction runs from 0 to 1."""
    eased = ease(fraction)
    return {joint: round(start[joint] + (end[joint] - start[joint]) * eased)
            for joint in end}
