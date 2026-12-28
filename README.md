# EilikBot Control

Drive an Eilik desk robot from your computer over USB: move its four motors, dance to its built-in music, show faces and words, and watch its sensors.

![EilikBot Control: motor sliders, dance and faces, sensors and speech](images/image.png)

An unofficial project, not endorsed by the maker of Eilik. Tested on one robot (model `103003`, firmware `13`) with macOS on Apple silicon.

## Quick start

Needs Python 3 on macOS or Linux. There is nothing to install.

1. Connect the robot by USB, switch it on and **wait for its eyes**.
2. Quit EnergizeLab if it is open. Only one program can use the port.
3. Start the app:

```sh
python3 eilik_ui.py          # opens http://127.0.0.1:8765
python3 eilik_ui.py --demo   # try it without a robot
```

On stock firmware the arms can spin continuously. Read [FIRMWARE.md](FIRMWARE.md) for the fix.

## Features

| Panel | What you can do |
|---|---|
| Motors | Move each arm, the head and the base. With **Live** on, sliders follow the robot |
| Dance | Choose a track, speed and length |
| Animate, Faces | Gestures (wave, cheer, hug and more) and facial expressions |
| Sensors | See the touch pads and power button |
| Say a word | Text on the robot's screen, with speech from the computer (macOS only) |
| Built-in routines | Play the robot's own sound, face and motion |

**Stop** ends the current action, its sound and the speech, then returns to the home pose.

The full routine list is read from the EnergizeLab app if it is installed. Without it, only the music tracks are listed.

## Firmware

Basic motor control works on stock firmware 13. The [custom firmware](FIRMWARE.md) is needed for:

- arms that do not spin continuously
- dancing to the robot's music with your own motion
- **Live** positions and sensors
- the power button working normally after laptop control

## Script it

```sh
python3 eilik_api.py dance --bpm 90 --loops 4 --music
python3 eilik_api.py pose --head 1430 --left 900
python3 eilik_api.py stop
```

```python
from eilik_api import Eilik

with Eilik() as robot:
    robot.move(right=800, left=700, base=1450, head=1430, duration=0.5)
    robot.dance()
```

| Joint | Range | Home |
|---|---|---|
| `right`, `left` (arms) | 300 to 1450 | 1100, 950 |
| `base` | 1250 to 1650 | 1450 |
| `head` | 1390 to 1500 | 1450 |

Values are servo units, not degrees. The head and base ranges keep the face toward you. Position sensors read about 1500 for anything above 1480.

`./eilik -h` lists the lower-level tools for device info, screen drawing and diagnostics.

## Troubleshooting

| Problem | Fix |
|---|---|
| Robot not found | Check that the cable carries data, and switch the robot on |
| Port busy or no reply | Quit EnergizeLab and other tools, then reconnect USB |
| Positions all read 0 | The robot is off or still starting. Wait for its eyes |
| Replies to ping only | It may be in update mode. Unplug USB, power-cycle, then reconnect |
| Power button ignored | Hold it for 3 to 4 seconds. If still stuck, unplug USB |
| Text upside down | Run `./eilik orient` |

## Project layout

```
eilik_ui.py, eilik_api.py, eilik_cli.py   entry points
eilikbot/         robot, protocol and USB serial code
eilikbot/app/     web panel
eilikbot/cli/     command line tools
tools/            build and flash firmware
tests/            offline tests
```

To add a panel action, write a function in `eilikbot/app/actions.py` and mark it `@action`.

Run the tests with `python3 -m unittest discover -s tests`. Firmware emulation tests are skipped unless `requirements-dev.txt` is installed in a virtual environment.

## More

- [FIRMWARE.md](FIRMWARE.md): what the custom firmware changes, and how to flash or restore it
- [PROTOCOL.md](PROTOCOL.md): the USB protocol
- Related work: [EilikSerialController](https://github.com/uDamocles/EilikSerialController), [eilik-local-voice-bridge](https://github.com/Schievelbein/eilik-local-voice-bridge), [PyEilik](https://pypi.org/project/pyeilik/)

[MIT License](LICENSE)
