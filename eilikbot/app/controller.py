"""Runs one action at a time, and stops everything on request."""
import threading
import time

from eilikbot.app.actions import ACTIONS

SETTLE = 1.0  # seconds for the robot to finish aborting before it is moved again


class Controller:
    def __init__(self, robot_factory, speaker, monitor, actions=ACTIONS):
        """robot_factory(wait) returns an unopened Robot."""
        self.robot_factory, self.speaker, self.actions = robot_factory, speaker, actions
        self.monitor = monitor
        self.monitor_lock = threading.Lock()
        self.lock = threading.RLock()  # one change of job at a time
        self.robot = self.thread = self.job = self.error = None

    def state(self):
        return {"job": self.job, "error": self.error}

    def start(self, action, body):
        """Validate, end the current job, then run the new one in the background."""
        name, work, reply = self.actions[action](body)
        with self.lock:
            self.cancel()
            self.robot = self.robot_factory(wait=3)
            self.job, self.error = name, None
            self.thread = threading.Thread(target=self._run, args=(self.robot, work), daemon=True)
            self.thread.start()
        return reply

    def _run(self, robot, work):
        try:
            with robot:
                work(robot, self.speaker)
        except Exception as err:
            self.error = str(err) or type(err).__name__
        finally:
            self.job = None

    def cancel(self):
        """End the running job. What the robot plays by itself carries on."""
        with self.lock:
            if self.robot:
                self.robot.stop.set()
            if self.thread:
                self.thread.join(10)
                if self.thread.is_alive():
                    raise RuntimeError("%s did not stop; unplug the robot" % self.job)

    def stop(self):
        """Silence the voice and the robot, then glide home, even when idle."""
        with self.lock:
            self.speaker.stop()
            self.cancel()
            self.error = None
            with self.robot_factory(wait=1) as robot:
                robot.silence()
                time.sleep(SETTLE)
                robot.sync()  # the routine may have moved the joints
                robot.home(1.0)

    def live(self):
        """Positions and sensors, without disturbing the robot or the running job."""
        with self.monitor_lock:
            return self.monitor.read()

    def unwatch(self):
        """Release the port the live readings use."""
        with self.monitor_lock:
            self.monitor.close()

    def read(self):
        with self.lock:
            self.cancel()
            with self.robot_factory(wait=1) as robot:
                return robot.read()
