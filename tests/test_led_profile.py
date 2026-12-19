"""Run the compiled LED main loop with simulated SysTick, DMA and I2C events."""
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
SYST_CTRL = 0xE000E010
GPIOC_CRH = 0x40011004
GPIOC_BSRR = 0x40011010
I2C_DR = 0x40005410
I2C_SR1 = 0x40005414
PIN = 1 << 13


def run_pattern(binary, status):
    """Inject one nominal millisecond per SysTick poll, not wall time."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    cpu.mem_map(FLASH, 65536)
    cpu.mem_map(RAM, 20480)
    cpu.mem_map(0x40000000, 0x24000)
    cpu.mem_map(0xE000E000, 0x2000)
    cpu.mem_write(FLASH, binary)
    sp, reset = struct.unpack_from("<II", binary)
    cpu.reg_write(UC_ARM_REG_SP, sp)

    def put(addr, value):
        cpu.mem_write(addr, struct.pack("<I", value))

    def get(addr):
        return struct.unpack("<I", cpu.mem_read(addr, 4))[0]

    put(GPIOC_CRH, 0x44444444)
    put(0x40020000, 1 << 13)  # DMA1 channel 4 transfer complete
    put(I2C_SR1, 1)  # START sent
    ticks = 0
    transitions = []
    addresses = []
    messages = []

    def on_timer(cpu, access, addr, size, value, data):
        nonlocal ticks
        ticks += 1
        put(SYST_CTRL, get(SYST_CTRL) | (1 << 16))
        if ticks == 3000:
            cpu.emu_stop()

    def on_write(cpu, access, addr, size, value, data):
        if addr == GPIOC_BSRR:
            transitions.append((ticks, value))
        elif addr == I2C_DR:
            addresses.append(value)
            put(I2C_SR1, status)
        elif addr == 0x40020050:  # DMA1 CMAR4, set after the transfer length
            messages.append(bytes(cpu.mem_read(value, get(0x40020048))))

    cpu.hook_add(UC_HOOK_MEM_READ, on_timer, begin=SYST_CTRL, end=SYST_CTRL)
    cpu.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=0x40000000, end=0x40023FFF)
    cpu.emu_start(reset, 0, timeout=3_000_000, count=2_000_000)
    return ticks, transitions, addresses, messages, get


class LedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name)
        cls.facts = observe(next((ROOT / "examples/rev-a").glob("*.eprj3")), DEFAULT)
        for name, led, address in [("normal", False, None), ("lamp", True, None), ("oled", True, 0x3C)]:
            deliver(cls.root / name, cls.facts, solve(cls.facts), pc13_led=led, probe_address=address)

    def test_only_explicit_profile_uses_pc13_and_systick(self):
        binary = (self.root / "normal/firmware.bin").read_bytes()
        ticks, transitions, addresses, messages, get = run_pattern(binary, 2)
        self.assertEqual((ticks, transitions, addresses), (0, [], []))
        self.assertEqual(get(GPIOC_CRH), 0x44444444)
        self.assertEqual(len(messages), 1)

    def test_compiled_pulses_and_one_shot_address(self):
        for name, status, count, message in [
            ("lamp", 2, 1, None), ("oled", 2, 2, b"BOOT ACK\r\n"),
            ("oled", 1 << 10, 3, b"BOOT NACK\r\n"),
            ("oled", 1 << 8, 3, b"BOOT BUS ERROR\r\n"),
            ("oled", 0, 3, b"BOOT BUS ERROR\r\n"),
        ]:
            with self.subTest(status=status, profile=name):
                binary = (self.root / name / "firmware.bin").read_bytes()
                ticks, transitions, addresses, messages, get = run_pattern(binary, status)
                self.assertEqual(ticks, 3000)
                self.assertTrue(get(0x40021018) & (1 << 4))
                self.assertEqual(get(GPIOC_CRH), 0x44644444)
                self.assertEqual(get(SYST_CTRL) & 7, 5)
                self.assertEqual(get(SYST_CTRL + 4), 7999)
                self.assertEqual(addresses, [0x78] if message else [])
                self.assertEqual(messages[1:], [message] if message else [])
                expected = [(0, PIN)]
                for start in range(400, 400 * (count + 1), 400):
                    expected.extend([(start, PIN << 16), (start + 180, PIN)])
                expected.extend([(2800, PIN << 16), (2980, PIN)])
                self.assertEqual(transitions, expected)

    def test_reject_routed_pin_and_unsafe_profile_options(self):
        dest = self.root / "invalid"
        with self.assertRaisesRegex(BoardError, "PC13"):
            deliver(dest, dict(self.facts, pc13_nets=["OTHER"]), solve(self.facts), pc13_led=True)
        for enabled, address in [(False, 0x3C), (True, 0x78), (True, 0x07)]:
            with self.assertRaisesRegex(BoardError, "7-bit"):
                deliver(dest, self.facts, solve(self.facts), pc13_led=enabled, probe_address=address)
        self.assertFalse(dest.exists())
