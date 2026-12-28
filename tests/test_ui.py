import json
import struct
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eilikbot import joints, motion  # noqa: E402
from eilikbot.app.controller import Controller  # noqa: E402
from eilikbot.app.speaker import Mute  # noqa: E402
from eilikbot.app.web import make_handler  # noqa: E402
from eilikbot.link import DemoLink  # noqa: E402
from eilikbot.robot import Robot  # noqa: E402
from eilikbot.live import Monitor  # noqa: E402

SILENCE = (0xA6, struct.pack("<I", 1))


class UiTest(unittest.TestCase):
    def setUp(self):
        fake = self.fake = DemoLink()
        self.controller = Controller(
            lambda wait: Robot(wait=wait, link=lambda port: DemoLink(pose=fake.pose, log=fake.log)),
            Mute(), Monitor(lambda: DemoLink(pose=fake.pose)))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.controller, True))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/api/" % self.server.server_port

    def tearDown(self):
        self.controller.cancel()
        self.server.shutdown()
        self.server.server_close()

    def post(self, name, body=None, headers=None):
        request = urllib.request.Request(
            self.url + name, json.dumps(body or {}).encode(),
            headers or {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                return reply.status, json.load(reply)
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.load(err)

    def pose(self):
        return {joint: self.fake.pose[i] for joint, i in joints.IDS.items()}

    def finish(self):
        self.controller.thread.join(20)
        self.assertIsNone(self.controller.error)

    def test_every_action_runs(self):
        for name, body in (("move", {"joints": {"left": 9999}, "duration": 0}), ("home", {}),
                           ("gesture", {"name": "no"}), ("play", {"id": "6/07/05/02"}),
                           ("say", {"text": "hi", "aloud": False}),
                           ("say", {"text": "a much longer sentence " * 3, "aloud": False})):
            with self.subTest(name=name):
                self.assertEqual(self.post(name, body)[0], 200)
                self.finish()

    def test_gestures_stay_inside_limits(self):
        for name, steps in motion.GESTURES.items():
            for _, step in steps:
                for joint, value in step.items():
                    self.assertEqual(joints.clamp(joint, value), value, (name, joint))

    def assert_stopped(self):
        self.assertEqual(self.post("stop"), (200, {"job": None, "error": None}))
        self.assertIn(SILENCE, self.fake.log)
        self.assertEqual(self.pose(), joints.HOME)
        # nothing but the glide home is sent after the robot is silenced
        after = self.fake.log[self.fake.log.index(SILENCE) + 1:]
        self.assertEqual({instruction for instruction, _ in after}, {0xA1, 0xA2})

    def test_stop_ends_a_dance_and_its_music(self):
        self.post("dance", {"loops": 32, "music": "6/07/05/02"})
        self.assert_stopped()

    def test_stop_cuts_off_a_routine_the_panel_already_finished_starting(self):
        self.post("play", {"id": "6/07/05/02", "motion": True})
        self.finish()
        self.assert_stopped()

    def test_bad_input_is_reported_without_ending_the_current_job(self):
        self.post("dance", {"loops": 32})
        for name, body in (("play", {"id": "nope"}), ("emote", {"name": "x"}), ("say", {"text": " "})):
            self.assertEqual(self.post(name, body)[0], 400)
        self.assertEqual(self.controller.job, "dance")

    def test_live_readings_follow_the_robot_while_a_job_runs(self):
        self.post("dance", {"loops": 32})
        status, reply = self.post("live")
        self.assertEqual(status, 200)
        self.assertEqual([s["pressed"] for s in reply["sensors"]], [False] * 4)
        self.assertEqual(self.controller.job, "dance")
        self.assertEqual(set(reply["pose"]), set(joints.IDS))

    def test_live_readings_send_no_motion_or_mode_commands(self):
        self.fake.pose[3] = 1300
        self.assertEqual(self.post("live")[1]["pose"]["base"], 1300)
        self.assertEqual(self.fake.log, [])

    def test_cross_site_requests_are_refused(self):
        self.assertEqual(self.post("home", headers={"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.post("home", headers={
            "Content-Type": "application/json", "Host": "evil.example"})[0], 403)


if __name__ == "__main__":
    unittest.main()
