# Superseded support notes — do not submit as a current diagnosis

The user subsequently confirmed autonomous joint movement both unplugged and with
USB attached. The earlier general motion-failure/repair assessment below is
withdrawn. Current findings are in `../SERVO_FINDINGS.md`.

---

# Eilik motion failure — support notes

Model: 103003. Running firmware reported over USB: 13.

All joints remain immobile during normal autonomous operation, with USB disconnected,
after both an ordinary restart and a 15-second collar-button force reboot. The
screen responds to touch. Whether the robot has completed a full charge on a
separate 5V / 1A supply has not yet been established.

USB device info, screen reads, and servo feedback work. Reported servo positions:
right arm 1227, left arm 595, body 1508, head 1495.

A small head target (1525) was acknowledged through the documented 0x61 servo
command, but ten position samples remained at 1495. A restore target of 1495 was
then sent. The 0xA2 and checked 0x60 paths also produced no verified movement.

No firmware was flashed and no SD card formatting was performed. The installed
application's bundled catalog lists firmware 9, so it does not match the running
firmware and has not been installed as a recovery attempt.

Please advise on diagnosing servo power/controller faults or the appropriate
recovery procedure for this model and firmware.

Raw USB identity and positions: servo-report.json.
