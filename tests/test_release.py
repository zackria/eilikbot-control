"""Run the built release patch in an emulator. Skipped without unicorn."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import patch_firmware as fw  # noqa: E402

try:
    import unicorn
    from unicorn import arm_const as arm
except ImportError:
    unicorn = None

POWER, STATE, FINISHED, STOP = 0x20004918, 0x20004964, 0x20006686, 0x20000000


@unittest.skipUnless(unicorn and fw.STOCK.exists(), "needs unicorn and the stock image")
class ReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = fw.build(fw.xor(fw.STOCK.read_bytes()))
        offset = fw.HOST_SITES[0] - fw.APP_BASE
        first, second = struct.unpack_from("<HH", cls.image, offset)
        sign = (first >> 10) & 1
        i1, i2 = 1 - (((second >> 13) & 1) ^ sign), 1 - (((second >> 11) & 1) ^ sign)
        delta = (sign << 24 | i1 << 23 | i2 << 22 | (first & 0x3FF) << 12
                 | (second & 0x7FF) << 1) - (sign << 25)
        cls.entry = fw.HOST_SITES[0] + 4 + delta

    def run_patch(self, mode, usb, host, state, finished):
        """Returns (where it ended up, state argument)."""
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
        uc.mem_map(0x08000000, 0x40000)
        uc.mem_map(0x20000000, 0x10000)
        uc.mem_write(fw.APP_BASE, self.image)
        for address, value in ((POWER, mode), (POWER + 0x20, usb), (POWER + 0x24, host),
                               (STATE, state), (FINISHED, finished)):
            uc.mem_write(address, bytes([value]))
        uc.mem_write(0x20000800, struct.pack("<I", 123456))  # millisecond clock
        uc.reg_write(arm.UC_ARM_REG_R0, POWER)
        uc.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        ended = []

        def hook(emulator, address, size, data):
            if address in (fw.SET_STATE, fw.HOST_STATE):
                ended.append((address, emulator.reg_read(arm.UC_ARM_REG_R0),
                              emulator.reg_read(arm.UC_ARM_REG_R1)))
                emulator.emu_stop()

        uc.hook_add(unicorn.UC_HOOK_CODE, hook)
        uc.emu_start(self.entry | 1, STOP, count=100)
        self.timer = struct.unpack("<I", uc.mem_read(POWER + 0x30, 4))[0]
        self.pending = uc.mem_read(POWER + 0x34, 1)[0]
        return ended[0]

    def test_every_combination(self):
        for mode in (0, 3):
            for usb in (0, 1):
                for host in (0, 1):
                    for state in (0x14, 0x15):
                        for finished in (0, 1):
                            with self.subTest(mode=mode, usb=usb, host=host,
                                              state=state, finished=finished):
                                end, r0, r1 = self.run_patch(mode, usb, host, state, finished)
                                if mode != 0 or host or state != 0x15 or not finished:
                                    self.assertEqual((end, r0), (fw.HOST_STATE, POWER))
                                else:
                                    want = 0x14 if usb else 0
                                    self.assertEqual((end, r0, r1), (fw.SET_STATE, STATE, want))
                                    self.assertEqual((self.timer, self.pending),
                                                     (123456, 1) if usb else (0, 0))

    def test_takeover_guard(self):
        for mode in range(5):
            for flag in (0, 1):
                with self.subTest(mode=mode, flag=flag):
                    uc = unicorn.Uc(unicorn.UC_ARCH_ARM,
                                    unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
                    uc.mem_map(0x08000000, 0x40000)
                    uc.mem_map(0x20000000, 0x10000)
                    uc.mem_write(fw.APP_BASE, self.image)
                    uc.mem_write(POWER, bytes([mode]))
                    uc.mem_write(POWER + 0x24, bytes([flag]))
                    uc.reg_write(arm.UC_ARM_REG_R0, POWER)
                    # Run the patched call itself, up to the instruction after it.
                    uc.emu_start(fw.TAKEOVER_SITE | 1, fw.TAKEOVER_SITE + 4, count=100)
                    self.assertEqual(uc.reg_read(arm.UC_ARM_REG_R0),
                                     0 if mode in (2, 4) else flag)

    def test_sensor_read_address(self):
        for offset in (0, 4, 0x7FF, 0x800, 0x801, 0x900, 0xFFFF):
            with self.subTest(offset=offset):
                uc = unicorn.Uc(unicorn.UC_ARCH_ARM,
                                unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
                uc.mem_map(0x08000000, 0x40000)
                uc.mem_write(fw.APP_BASE, self.image)
                uc.reg_write(arm.UC_ARM_REG_R0, offset)
                uc.emu_start(fw.SENSOR_SITE | 1, fw.SENSOR_SITE + 4, count=100)
                self.assertEqual(uc.reg_read(arm.UC_ARM_REG_R2),
                                 {0x800: 0x2000354C, 0x900: 0x2000018E}.get(offset, 0x0803F000 + offset))


if __name__ == "__main__":
    unittest.main()
