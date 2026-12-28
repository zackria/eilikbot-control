"""Inspect the bundled firmware without modifying the robot or firmware file."""
import argparse
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS

parser = argparse.ArgumentParser()
parser.add_argument('start', type=lambda x: int(x, 0))
parser.add_argument('end', type=lambda x: int(x, 0))
parser.add_argument('--firmware', default='/Applications/EnergizeLab.app/Contents/Frameworks/resource/EL/update.bin')
args = parser.parse_args()
print('Static bundled image only: verify its version matches the running robot before applying conclusions.', file=sys.stderr)
raw = Path(args.firmware).read_bytes()
image = bytes(value ^ (0x80 if i % 2 == 0 else 1) for i, value in enumerate(raw))
for ins in Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS).disasm(image[args.start-0x08000000:args.end-0x08000000], args.start):
    print(f'{ins.address:08x}: {ins.mnemonic:8} {ins.op_str}')
