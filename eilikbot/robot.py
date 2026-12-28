"""High-level robot: glide, dance, play built-in items, draw on the screen.

    with Robot() as robot:
        robot.move(head=1430, left=900, duration=0.5)
        robot.dance(music=SONG)
"""
import struct
import threading
import time

from eilikbot.catalog import SILENCE, SOUND_ONLY, routine_number
from eilikbot.device import parse_positions
from eilikbot.errors import ProtocolError
from eilikbot.joints import BLIND, HOME, IDS, clamp, targets_payload
from eilikbot.link import UsbLink
from eilikbot.motion import PHRASE, choreography, interpolate
from eilikbot.screen import canvas_to_fb

RATE = 0.025  # seconds between target frames


class Robot:
    def __init__(self, port=None, wait=90, link=UsbLink, commanded=None):
        self.port_name = port
        self.wait = wait  # seconds to wait for the robot to be switched on
        self.connect = link
        self.link = None
        self.last = None  # where each move starts from
        # Last target per joint; share one dict between connections to keep it.
        self.commanded = {} if commanded is None else commanded
        self.stop = threading.Event()  # set it to end a move or dance early

    def __enter__(self):
        self.link = self.connect(self.port_name)
        try:
            self._wait_until_ready()
        except BaseException:
            self.link.close()
            raise
        return self

    def __exit__(self, *exc):
        self.link.close()

    def _wait_until_ready(self):
        # While booting or in standby every position reads 0.
        end = time.monotonic() + self.wait
        while True:
            positions = self.read()
            if any(positions.values()):
                break
            if time.monotonic() > end:
                raise ProtocolError("robot reads all zero; switch it on and wait for its eyes")
            time.sleep(0.5)
        self.sync(positions)

    def sync(self, positions=None):
        """Start the next move from where the joints are now."""
        positions = positions or self.read()
        self.last = {}
        for joint, value in positions.items():
            target = self.commanded.get(joint, 0)
            hidden = value >= BLIND and target >= BLIND  # the reading is flat up here
            self.last[joint] = target if hidden else clamp(joint, value)

    def _command(self, instruction, data, what):
        reply = self.link.request(instruction, data)
        if reply[:1] != b"\x01":
            raise ProtocolError("%s rejected: %s" % (what, reply.hex()))

    def read(self):
        """Measured positions. Anything above about 1475 reads as roughly 1500."""
        positions = parse_positions(self.link.request(0xA1))
        return {joint: positions[i] for joint, i in IDS.items()}

    def play(self, path, motion=True):
        """Start stock item `path`, e.g. "6/07/05/02". It keeps playing on the robot.

        motion=False leaves the motors to you. It needs the custom firmware
        (tools/patch_firmware.py); stock firmware plays the motion anyway.
        """
        number = routine_number(path) + (0 if motion else SOUND_ONLY)
        self._command(0xA6, struct.pack("<I", number), "play")
        if motion:
            self.commanded.clear()  # the routine takes the joints elsewhere

    def silence(self):
        """Cut off whatever the robot is playing: sound, face and motion."""
        self._command(0xA6, struct.pack("<I", SILENCE), "stop")

    def show(self, canvas):
        self._command(0xA4, canvas_to_fb(canvas), "picture")

    def _send(self, pose):
        self._command(0xA2, targets_payload(pose), "move")
        self.last.update(pose)
        self.commanded.update(pose)

    def move(self, duration=0.4, **joints):
        """Glide the named joints to new values over `duration` seconds.

        Joints not named are sent nothing, so they stay where they were put.
        """
        goal = {joint: clamp(joint, value) for joint, value in joints.items()}
        start, began = {joint: self.last[joint] for joint in goal}, time.monotonic()
        while goal and not self.stop.is_set():
            fraction = 1.0 if duration <= 0 else min(1.0, (time.monotonic() - began) / duration)
            self._send(interpolate(start, goal, fraction))
            if fraction >= 1.0:
                return
            time.sleep(RATE)

    def home(self, duration=0.8):
        self.move(duration=duration, **HOME)

    def dance(self, bpm=100, loops=4, music=None):
        """Dance for `loops` 8-beat phrases. With `music`, play that stock audio."""
        beat, total = 60.0 / bpm, loops * PHRASE
        self.home()
        if music and not self.stop.is_set():
            self.play(music, motion=False)
        try:
            began = time.monotonic()
            while not self.stop.is_set():
                beats = (time.monotonic() - began) / beat
                if beats >= total:
                    break
                self._send(choreography(beats, total))
                time.sleep(RATE)
        finally:
            self.home()  # does nothing once stopped; whoever stopped decides what next
