"""Run the linked Thumb reset/startup code; decode the MMIO writes back to pad names."""
from __future__ import annotations

import hashlib
import io
import struct
from pathlib import Path

from .core import BoardError, solve

FLASH, RAM = 0x08000000, 0x20000000


def verify(facts: dict, elf: Path) -> dict:
    try:
        from elftools.elf.elffile import ELFFile
        from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
        from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC
    except ImportError as exc:
        raise BoardError("Install the verification dependencies: python -m pip install '.[verify]'") from exc
    if solve(facts)["status"] != "ready":
        raise BoardError("Cannot certify firmware against conflicting electrical requirements")
    binary = elf.read_bytes()
    executable = ELFFile(io.BytesIO(binary))
    if executable["e_machine"] != "EM_ARM" or not executable.little_endian:
        raise BoardError("Expected a little-endian Cortex-M ELF")
    symbols = executable.get_section_by_name(".symtab")
    if not symbols:
        raise BoardError("Verification needs the ELF symbol table")

    def address(name):
        values = symbols.get_symbol_by_name(name)
        if not values:
            raise BoardError(f"ELF has no {name} symbol")
        return values[0]["st_value"] & ~1

    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    cpu.mem_map(FLASH, 65536)
    cpu.mem_map(RAM, 20480)
    cpu.mem_map(0x40000000, 0x24000)
    cpu.mem_map(0xe000e000, 0x2000)
    for seg in executable.iter_segments():
        if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
            start = seg["p_paddr"]
            if not FLASH <= start <= FLASH + 65536 - seg["p_filesz"]:
                raise BoardError("Unexpected ELF load segment outside STM32F103C8 flash")
            cpu.mem_write(start, seg.data())
    for base in (0x40010800, 0x40010c00):
        cpu.mem_write(base, struct.pack("<II", 0x44444444, 0x44444444))
    cpu.mem_write(0x40021000, struct.pack("<I", 0x83))  # RCC.CR reset, HSI on/ready

    def read(addr):
        return struct.unpack("<I", cpu.mem_read(addr, 4))[0]

    sp, reset = read(FLASH), read(FLASH + 4)
    if sp != RAM + 20480 or reset != address("Reset_Handler") + 1:
        raise BoardError("Invalid STM32F103C8 reset vector")
    cpu.reg_write(UC_ARM_REG_SP, sp)
    writes = []

    def record(cpu, access, addr, size, value, user):
        writes.append({"addr": f"0x{addr:08x}", "value": f"0x{value:08x}"})

    for low, high in ((0x40000000, 0x40023fff), (0xe000e000, 0xe000ffff)):
        cpu.hook_add(UC_HOOK_MEM_WRITE, record, begin=low, end=high)
    app = address("app_main")
    try:
        cpu.emu_start(reset, app, timeout=2_000_000, count=120000)
    except UcError as exc:
        raise BoardError(f"ARM startup stopped: {exc}") from exc
    if cpu.reg_read(UC_ARM_REG_PC) != app:
        raise BoardError("ARM startup failed to reach app_main")
    checks = []

    def check(name, observed, expected):
        checks.append({"check": name, "actual": observed, "expected": expected, "ok": observed == expected})

    roles = {key: item["pad"] for key, item in facts["roles"].items()}
    mapr = read(0x40010004)
    # Reverse decode actual registers. This path does not consume the generator's macros or board_plan.
    actual_i2c = ("PB8","PB9") if mapr & 2 else ("PB6","PB7")
    apb2, apb1 = read(0x40021018), read(0x4002101c)
    enabled = [n for n, on in [(1, apb2 & (1<<14)), (2, apb1 & (1<<17))] if on]
    actual_uart = ()
    if enabled == [1]:
        actual_uart = ("PB6","PB7") if mapr & 4 else ("PA9","PA10")
    elif enabled == [2]:
        actual_uart = ("PD5","PD6") if mapr & 8 else ("PA2","PA3")
    check("I2C pins inferred from AFIO", list(actual_i2c), [roles["scl"], roles["sda"]])
    check("UART pins inferred from APB and AFIO", list(actual_uart), [roles["tx"], roles["rx"]])
    check("SWD/JTAG reset mapping", (mapr >> 24) & 7, 0)
    check("AFIO and GPIO bank clocks", apb2 & 13, 13)
    check("I2C1 APB1 clock enabled", (apb1 >> 21) & 1, 1)
    check("DMA1 AHB clock enabled", read(0x40021014) & 1, 1)
    check("HSI system clock source and APB divisors", read(0x40021004) & 0x3fff, 0)
    modes = {roles[r]: mode for r, mode in (("scl",14),("sda",14),("tx",10),("rx",4))}
    untouched = []
    for bank, base in (("A", 0x40010800), ("B", 0x40010c00)):
        for pin in range(16):
            key = f"P{bank}{pin}"
            nibble = (read(base + 4 * (pin // 8)) >> (4 * (pin % 8))) & 15
            if key in modes:
                check(f"{key} GPIO mode", nibble, modes[key])
            elif nibble != 4:
                untouched.append(key)
    check("unassigned GPIO changed", untouched, [])
    check("I2C1 enabled", read(0x40005400) & 1, 1)
    check("I2C peripheral clock MHz", read(0x40005404) & 63, 8)
    check("I2C 100 kHz divider", read(0x4000541c), 40)
    check("I2C rise time", read(0x40005420), 9)

    # RM0008 DMA1 request mapping & interrupt vector table, indexed by the *schematic* TX pad.
    uart_base, channel, irq = (0x40004400, 7, 38) if roles["tx"] == "PA2" else (0x40013800, 4, 37)
    check("UART 115200 baud divider", read(uart_base + 8), 69)
    check("UART enabled, RX IRQ, TX and RX", read(uart_base + 12) & 0x202c, 0x202c)
    check("UART TX DMA request", read(uart_base + 20) & 128, 128)
    check("DMA1 TX channel peripheral address", read(0x40020010+(channel-1)*20), uart_base+4)
    check("DMA1 TX channel direction and increment", read(0x40020008+(channel-1)*20) & 0x91, 0x90)
    check("NVIC enables selected USART IRQ", read(0xe000e104), 1 << (irq-32))
    check("selected IRQ vector points to RX handler", read(FLASH + (16+irq)*4), address("uart_receive_irq")+1)
    failures = [x for x in checks if not x["ok"]]
    return {"passed": not failures, "method": "Unicorn ARMv7-M Thumb reset-to-app_main with memory-backed MMIO",
            "input_sha256": facts["source"]["sheet_sha256"], "elf_sha256": hashlib.sha256(binary).hexdigest(),
            "checks": checks, "failures": failures, "mmio_writes": writes}
