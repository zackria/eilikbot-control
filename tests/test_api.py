import unittest

from eilikbot import catalog, joints, motion


class ApiTests(unittest.TestCase):
    def test_arms_never_exceed_the_spin_threshold(self):
        for arm in ("right", "left"):
            self.assertEqual(joints.clamp(arm, 2400), 1450)

    def frames(self, total=32):
        return [motion.choreography(i * 0.05, total) for i in range(total * 20 + 1)]

    def test_dance_keeps_face_forward_and_arms_safe(self):
        for pose in self.frames():
            for joint, value in pose.items():
                self.assertEqual(joints.clamp(joint, value), value)

    def test_dance_is_smooth_and_returns_home(self):
        frames = self.frames()
        self.assertEqual(frames[0], joints.HOME)
        self.assertEqual(frames[-1], joints.HOME)
        # 0.05 beat is 30 ms at 100 bpm
        for before, after in zip(frames, frames[1:]):
            for joint in before:
                self.assertLessEqual(abs(after[joint] - before[joint]), 40)

    def test_payload(self):
        self.assertEqual(joints.targets_payload({"right": 800, "head": 1450}),
                         bytes.fromhex("02" "012003" "04aa05"))

    def test_interpolation_ends_exactly(self):
        start, end = {"head": 1300}, {"head": 1700}
        self.assertEqual(motion.interpolate(start, end, 0), start)
        self.assertEqual(motion.interpolate(start, end, 0.5), {"head": 1500})
        self.assertEqual(motion.interpolate(start, end, 1), end)

    def test_routine_number(self):
        self.assertEqual(catalog.routine_number("6/07/05/02"), 6070502)
        with self.assertRaises(ValueError):
            catalog.routine_number("6/07")

    def test_unknown_joint(self):
        with self.assertRaises(ValueError):
            joints.clamp("tail", 1000)


if __name__ == "__main__":
    unittest.main()
