"""Speech through the computer: the robot can only play its built-in sounds."""
import shutil
import subprocess


class Speaker:
    def __init__(self):
        self.process = None

    def say(self, words):
        self.stop()
        if shutil.which("say"):
            self.process = subprocess.Popen(["say", "--", words])

    def stop(self):
        process, self.process = self.process, None
        if process and process.poll() is None:
            process.terminate()


class Mute(Speaker):
    def say(self, words):
        pass
