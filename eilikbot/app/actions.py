"""What the panel can do. Add an action by writing a function and decorating it.

An action validates the request body and returns (job name, work, extra reply).
work(robot, speaker) runs on the controller's thread and should watch robot.stop.
"""
import random
import time

from eilikbot import catalog, font, screen
from eilikbot.joints import clamp
from eilikbot.motion import GESTURES

ACTIONS = {}
MAX_WORDS = 80


def action(function):
    ACTIONS[function.__name__] = function
    return function


def number(value, low, high):
    return min(high, max(low, float(value)))


def hold(robot, canvas, seconds):
    """Keep a picture on the screen; the robot redraws over a single frame."""
    end = time.monotonic() + seconds
    while True:
        robot.show(canvas)
        if time.monotonic() >= end or robot.stop.wait(0.08):
            return


@action
def move(body):
    joints = {j: clamp(j, v) for j, v in body["joints"].items()}
    seconds = number(body.get("duration", 0.3), 0, 3)
    return "move", lambda robot, _: robot.move(seconds, **joints), {}


@action
def home(body):
    return "home", lambda robot, _: robot.home(), {}


@action
def dance(body):
    bpm = number(body.get("bpm", 100), 40, 160)
    loops = int(number(body.get("loops", 4), 1, 32))
    music = body.get("music") or None
    if music:
        catalog.routine_number(music)
    return "dance", lambda robot, _: robot.dance(bpm, loops, music), {}


@action
def gesture(body):
    steps = GESTURES[body["name"]]

    def work(robot, _):
        for seconds, joints in steps:
            if robot.stop.is_set():
                return
            if joints:
                robot.move(seconds, **joints)
            else:
                robot.stop.wait(seconds)
        robot.home()
    return body["name"], work, {}


@action
def emote(body):
    name = body["name"]
    if name not in screen.EMOTIONS:
        raise ValueError("unknown face: %r" % name)
    return name + " face", lambda robot, _: hold(robot, screen.eyes(name), 4), {}


@action
def say(body):
    words = " ".join(str(body.get("text", "")).split())[:MAX_WORDS]
    if not words:
        raise ValueError("type something to say")
    aloud = bool(body.get("aloud", True))
    middle = (screen.W // 2, screen.H // 2)

    def work(robot, speaker):
        if aloud:
            speaker.say(words)
        size = font.fit_size(words)
        if font.text_width(words, size) <= screen.W:
            return hold(robot, font.render_text(words, size, middle), 3)
        width = font.text_width(words, 24)  # too long to fit: scroll it
        for x in range(screen.W, -width - 1, -3):
            if robot.stop.is_set():
                return
            robot.show(font.render_text(words, 24, (x, screen.H // 2), "lm"))
            time.sleep(0.03)
    return "say", work, {}


@action
def play(body):
    path, motion = str(body["id"]).strip(), bool(body.get("motion"))
    catalog.routine_number(path)
    return "play " + path, lambda robot, _: robot.play(path, motion=motion), {}


@action
def surprise(body):
    path = random.choice(catalog.routines())
    name, work, _ = play(dict(body, id=path))
    return name, work, {"id": path}
