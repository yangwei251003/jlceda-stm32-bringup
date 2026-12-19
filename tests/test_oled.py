"""Exercise the compiled display loop with a responding panel and a forced mid-frame fault."""
import struct
import tempfile
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP

from boardbringup.core import BoardError, DEFAULT, observe, solve
from boardbringup.firmware import deliver
from boardbringup.verify import FLASH, RAM

ROOT = Path(__file__).resolve().parents[1]
TICK, CR1, DR, SR1 = 0xe000e018, 0x40005400, 0x40005410, 0x40005414
PB_IN, PB_SET, PB_CLR = 0x40010c08, 0x40010c10, 0x40010c14


def run_display(binary, scl, inject=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in [(FLASH, 65536), (RAM, 20480), (0x40000000, 0x24000), (0xe000e000, 0x2000)]:
        cpu.mem_map(base, size)
    cpu.mem_write(FLASH, binary)
    sp, reset = struct.unpack_from("<II", binary)
    cpu.reg_write(UC_ARM_REG_SP, sp)

    def put(addr, word):
        cpu.mem_write(addr, struct.pack("<I", word))

    put(0x40020000, 0xffffffff)
    put(PB_IN, 0xffff)
    clock = 0
    packets = []
    packet = bytearray()
    recovered = []
    failed = False
    stopped = False

    def on_read(cpu, access, addr, size, value, data):
        nonlocal clock, stopped
        if addr == TICK:
            clock = (clock - 80000) & 0xffffff
            put(TICK, clock)
        if addr == CR1 and stopped:
            put(CR1, 1)
            stopped = False

    def on_write(cpu, access, addr, size, value, data):
        nonlocal failed, stopped
        if addr == CR1 and value == 0x101:
            packet.clear()
            put(SR1, 1)
        elif addr == DR:
            packet.append(value)
            if inject and not failed and len(packet) == 65:
                failed = True
                put(SR1, 0x200)
                put(PB_IN, 1 << scl)
            else:
                put(SR1, 2 if len(packet) == 1 else 0x84)
        elif addr in (PB_SET, PB_CLR):
            recovered.append((addr, value))
            if addr == PB_SET and value == 1 << scl:
                put(PB_IN, 0xffff)
        elif addr == CR1 and value == 0x201:
            stopped = True
            packets.append(bytes(packet))
            if len(packets) == (22 if inject else 20):
                cpu.emu_stop()

    for addr in (TICK, CR1):
        cpu.hook_add(UC_HOOK_MEM_READ, on_read, begin=addr, end=addr)
    cpu.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=0x40000000, end=0x40023fff)
    cpu.emu_start(reset, 0, timeout=3_000_000, count=2_000_000)
    return packets, recovered


class DisplayTests(unittest.TestCase):
    def test_bad_profile(self):
        facts = observe(next((ROOT / "examples/rev-a").glob("*.eprj3")), DEFAULT)
        for args in (dict(oled_address=0x78), dict(oled_address=0x3c, pc13_led=True)):
            with self.assertRaisesRegex(BoardError, "SSD1306"):
                deliver(Path("unused"), facts, solve(facts), **args)

    def test_first_frame_partial_update_and_recovery(self):
        for variant, pin, address in [("rev-a", 6, 0x3c), ("rev-b", 8, 0x3d)]:
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as temp:
                facts = observe(next((ROOT / "examples" / variant).glob("*.eprj3")), DEFAULT)
                target = Path(temp) / "display"
                deliver(target, facts, solve(facts), oled_address=address)
                binary = (target / "firmware.bin").read_bytes()
                for failure in (False, True):
                    packets, recovery = run_display(binary, pin, failure)
                    self.assertTrue(all(p[0] == address << 1 for p in packets))
                    if failure:
                        self.assertIn((PB_CLR, 1 << pin), recovery)
                        self.assertIn((PB_SET, 2 << pin), recovery)
                        packets = packets[2:]
                    else:
                        self.assertEqual(recovery, [])
                    self.assertEqual(len(packets), 20)
                    self.assertEqual(packets[0][1:3], b"\x00\xae")
                    for page in range(8):
                        self.assertEqual(packets[1+2*page][1:], bytes([0, 0xb0+page, 0, 16]))
                        pixels = packets[2+2*page]
                        self.assertEqual((pixels[1], len(pixels)), (0x40, 130))
                        self.assertTrue(any(pixels[2:]))
                    self.assertEqual(packets[17][1:], b"\x00\xaf")
                    self.assertTrue(2 < len(packets[19]) < 130)
