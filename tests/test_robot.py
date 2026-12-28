import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eilikbot.link import DemoLink  # noqa: E402
from eilikbot.robot import Robot  # noqa: E402


class BlindLink(DemoLink):
    """Reports positions the way the sensor does: flat above 1500."""

    def request(self, instruction, data=b""):
        reply = super().request(instruction, data)
        if instruction != 0xA1:
            return reply
        return reply[:1] + b"".join(struct.pack("<BH", i, min(v, 1511))
                                    for i, v in struct.iter_unpack("<BH", reply[1:]))


class BaseTurnTests(unittest.TestCase):
    def setUp(self):
        self.fake, self.commanded = BlindLink(), {}

    def robot(self):  # a new connection, as the panel makes for every action
        return Robot(link=lambda port: BlindLink(pose=self.fake.pose, log=self.fake.log),
                     commanded=self.commanded)

    def base_targets(self):
        return [value for instruction, data in self.fake.log if instruction == 0xA2
                for joint, value in struct.iter_unpack("<BH", data[1:]) if joint == 3]

    def test_moving_an_arm_leaves_the_base_alone(self):
        with self.robot() as robot:
            robot.move(0, base=1650)
        self.fake.log.clear()
        with self.robot() as robot:
            robot.move(0, left=800)
        self.assertEqual(self.base_targets(), [])
        self.assertEqual(self.fake.pose[3], 1650)

    def test_move_starts_from_the_commanded_value_the_sensor_cannot_see(self):
        with self.robot() as robot:
            robot.move(0, base=1650)
        self.fake.log.clear()
        with self.robot() as robot:
            robot.move(0.1, base=1600)
        self.assertTrue(all(1600 <= v <= 1650 for v in self.base_targets()), self.base_targets())


if __name__ == "__main__":
    unittest.main()
