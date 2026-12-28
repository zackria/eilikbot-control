# USB protocol

USB serial, vendor and product ID `28E9:018A`. The baud rate does not matter. Wait for each reply before sending the next command.

## Frame

```
AA AA AA | length (u16) | instruction | data | checksum
length   = len(data) + 4
checksum = (0xFF - sum(length bytes, instruction, data)) & 0xFF
```

Numbers are little-endian. Example ping: `AA AA AA 04 00 01 FA`. Frames with a bad checksum are dropped. Replies on the `0x50` channel start with `FF FF` instead.

## Instructions

| Code | Meaning |
|---|---|
| `0x01` | Ping and device info |
| `0x20` | Read the 2 KB config page |
| `0x21` | Read part of it: offset (u16), length (u16). The reply has no frame |
| `0x50` | App channel: handshake, face playback, servo activation |
| `0x60`, `0x61` | Alternative servo channels |
| `0xA1` | Read positions: status, then four `id, position (u16)` |
| `0xA2` | Set positions: count, then `id, position (u16)` for each |
| `0xA3` | Read the screen (1,024 bytes) |
| `0xA4` | Write the screen (1,024 bytes) |
| `0xA6` | Play a built-in item by number (u32) |

`0xA1`, `0xA2` and the other host commands put the robot into laptop mode.

Servo IDs: 1 right arm, 2 left arm, 3 base, 4 head.

The screen is 128x64, monochrome: 8 pages of 128 columns, least significant bit at the top.

## Built-in items

Items are named `kind/group/set/item/variant`: `a` motion, `e` face, `w` sound. `0xA6` takes the seven digits after the kind, so `6/07/05/02` is `6070502`. Item `1` has no files, so playing it stops whatever is running.

## RAM reads (custom firmware)

| `0x21` offset | Length | Returns |
|---|---|---|
| `0x800` | 128 | Four 32-byte button records (power, three touch pads): state at +9 (2 or 5 while held), last press time at +12 |
| `0x900` | 152 | Four 38-byte servo records in ID order: position at +6 |

Other offsets read the config page, as on stock firmware.

## Do not send

- `0x02`-`0x05`: update and flash. Only `tools/flash.py` should use them.
- `0x31`, `0x41`, `0x42`: write or format stored data.
- Unknown instruction numbers.
- On `0x50`, extreme values in the body input. A value of `0` swung the base far outside its safe range until a power cycle. Centre is `0x200`.
