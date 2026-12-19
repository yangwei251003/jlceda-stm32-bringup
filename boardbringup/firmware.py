"""Render the board-dependent header; keep the application and drivers stable."""
from __future__ import annotations

import difflib
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .core import HERE, BoardError

FLAGS = ["-mcpu=cortex-m3", "-mthumb", "-Os", "-std=c11", "-ffreestanding",
         "-fno-builtin", "-Wall", "-Wextra", "-Werror", "-ffunction-sections", "-fdata-sections",
         "-nostdlib", "-Wl,--build-id=none", "-Wl,--gc-sections"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def header(plan: dict, facts: dict) -> str:
    if plan["status"] != "ready":
        raise BoardError("Cannot emit firmware from a blocked plan")
    pins = {role: item["pad"] for role, item in facts["roles"].items()}
    u1 = plan["uart"].startswith("USART1_")
    remap = (2 if plan["i2c"] == "I2C1_PB8_PB9" else 0) | (4 if plan["uart"] == "USART1_PB6_PB7" else 0)
    settings = {
        "BOARD_MAPR": f"0x{remap:08x}", "I2C_SCL_PIN": pins["scl"][2:], "I2C_SDA_PIN": pins["sda"][2:],
        "UART_BASE": "0x40013800" if u1 else "0x40004400",
        "UART_APB2_ENABLE": "0x4000" if u1 else "0", "UART_APB1_ENABLE": "0" if u1 else "0x20000",
        "UART_GPIO": "0x40010800" if pins["tx"][1] == "A" else "0x40010c00",
        "UART_TX_PIN": pins["tx"][2:], "UART_RX_PIN": pins["rx"][2:],
        "UART_IRQ": "37" if u1 else "38", "UART_DMA_TX": "4" if u1 else "7",
    }
    return "#pragma once\n" + "".join(f"#define {key} {value}u\n" for key, value in settings.items())


def build_tree(directory: Path) -> dict:
    gcc = shutil.which("arm-none-eabi-gcc")
    objcopy = shutil.which("arm-none-eabi-objcopy")
    if not gcc or not objcopy:
        raise BoardError("arm-none-eabi-gcc and arm-none-eabi-objcopy are required on PATH")
    args = [*FLAGS, "-T", "firmware.ld", "startup.c", "board.c", "app.c", "-o", "firmware.elf"]
    subprocess.run([gcc, *args], cwd=directory, check=True, timeout=60)
    subprocess.run([objcopy, "-O", "binary", "firmware.elf", "firmware.bin"],
                   cwd=directory, check=True, timeout=30)
    version = subprocess.check_output([gcc, "-dumpfullversion"], encoding="utf8").strip()
    return {"compiler": "arm-none-eabi-gcc", "version": version, "arguments": args,
            "app_sha256": sha(directory / "app.c"), "elf_sha256": sha(directory / "firmware.elf"),
            "bin_sha256": sha(directory / "firmware.bin")}


def json_file(path: Path, data: dict):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def deliver(out: Path, facts: dict, decision: dict, previous=None, trace=None,
            *, pc13_led: bool = False, probe_address: int | None = None,
            oled_address: int | None = None) -> dict:
    from .verify import verify
    if decision["status"] != "ready":
        raise BoardError("Blocked: " + " | ".join(decision["faults"]))
    if pc13_led and facts.get("pc13_nets") != []:
        raise BoardError("PC13 is already routed or its availability is unknown")
    if probe_address is not None and (not pc13_led or type(probe_address) is not int
                                      or not 0x08 <= probe_address <= 0x77):
        raise BoardError("Startup probe requires the PC13 profile and a valid 7-bit address")
    if oled_address is not None and (type(oled_address) is not int or oled_address not in (0x3c, 0x3d)
                                     or pc13_led or probe_address is not None):
        raise BoardError("SSD1306 needs 0x3c or 0x3d and cannot be combined with the PC13 profile")
    dest = out.resolve()
    if dest.exists():
        raise BoardError(f"Output exists: {dest.name}. Choose a new directory.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    lock = dest.with_name("." + dest.name + ".lock")
    lock.touch(exist_ok=False)
    try:
        with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
            stage = Path(scratch) / "firmware"
            shutil.copytree(HERE / "_firmware", stage)
            profile = "#pragma once\n"
            if oled_address is not None:
                profile += f"#define OLED_SSD1306 0x{oled_address:02x}u\n"
            if pc13_led:
                profile += "#define BENCH_PC13 1\n"
                if probe_address is not None:
                    profile += f"#define BENCH_ADDRESS 0x{probe_address:02x}u\n"
            (stage / "profile.h").write_bytes(profile.encode())
            new = header(decision, facts)
            (stage / "board_config.h").write_bytes(new.encode())
            json_file(stage / "source.json", facts)
            json_file(stage / "decision.json", decision)
            if trace:
                json_file(stage / "model-run.json", trace)
            if previous:
                old_facts, old_plan = previous
                old = header(old_plan, old_facts)
                patch = difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                             "a/board_config.h", "b/board_config.h")
                (stage / "migration.patch").write_bytes("".join(patch).encode())
                json_file(stage / "source-before.json", old_facts)
            build = build_tree(stage)
            build["pc13_led"] = pc13_led
            build["startup_probe_7bit"] = probe_address
            if oled_address is not None:
                build["ssd1306_address_7bit"] = oled_address
            json_file(stage / "build.json", build)
            result = verify(facts, stage / "firmware.elf")
            if not result["passed"]:
                raise BoardError("Emulation rejected the generated ELF: " + str(result["failures"]))
            json_file(stage / "verify.json", result)
            if dest.exists():
                raise BoardError("Destination was created concurrently")
            stage.rename(dest)
    finally:
        lock.unlink(missing_ok=True)
    return {"output": str(out), "decision": decision, "build": build, "verify": result}
