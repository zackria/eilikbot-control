# Custom firmware

> **Risk.** Flashing replaces the robot's application, which cannot be read back first. If a bad image stops the robot reaching update mode, recovery may mean opening it and using an ST-Link (SWD).

For model `103003`, firmware `13` only.

## What it changes

| Change | Why |
|---|---|
| Arm positions capped at 1450 | Arms spin continuously above about 1475 |
| `0xA6` with `2000000000 + ID` plays sound and face only | Lets the computer control motion over the robot's music |
| Laptop mode released in standby after 2 s of quiet | Stock stays in it until USB is unplugged, and the screen never turns off |
| Laptop reads ignored during start-up and shutdown | They interrupted the animation and left the power button dead |
| `0x21` can read button and servo records | Powers **Live** without entering laptop mode |

Playing an item (`0xA6`) during start-up can still interrupt it, so wait for the eyes.

## Build

Get the stock image from the vendor and save it under this name. The build refuses any other version.

```sh
mkdir -p firmware
curl -o firmware/stock-server-4139a14c.bin https://file.energizelab.com.cn/103003/update.bin
python3 tools/patch_firmware.py
```

This writes `firmware/patched-arm-limit-sound-release.bin`. Keep the stock image: it is how you restore the robot.

## Flash

Quit EnergizeLab and the app first.

```sh
python3 tools/flash.py check firmware/patched-arm-limit-sound-release.bin
python3 tools/flash.py boot      # restart into update mode
python3 tools/flash.py flash firmware/patched-arm-limit-sound-release.bin --yes
```

`python3 tools/flash.py status` reports whether the robot is running the application or the bootloader.

## Restore stock

```sh
python3 tools/flash.py boot
python3 tools/flash.py flash firmware/stock-server-4139a14c.bin --yes
```

On stock firmware the arms can spin again.

## Hardware notes

GD32F303 (Cortex-M4). Image files are obfuscated with a repeating XOR of `80 01`.

| Flash range | Contents |
|---|---|
| `0x08000000`-`0x0800CFFF` | Bootloader, never written by these tools |
| `0x0800D000`-`0x0803EFFF` | Application |
| `0x0803F000`-`0x0803FFFF` | Config page |

The config page holds 32-bit counters that help diagnose power problems: `0x130` power-ons, `0x134` completed start-ups, `0x138` button shutdowns. They are saved at shutdown.
