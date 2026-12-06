"""Regenerate the editable interface schematics with EasyEDA's pinned MIT builder."""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

# ST DS5319, LQFP48 pinout. Coordinates describe the drawing, in 10-mil units.
PIN_NAMES = (
    "VBAT PC13 PC14 PC15 PD0 PD1 NRST VSSA VDDA PA0 PA1 PA2 PA3 PA4 PA5 PA6 "
    "PA7 PB0 PB1 PB2 PB10 PB11 VSS_1 VDD_1 PB12 PB13 PB14 PB15 PA8 PA9 PA10 "
    "PA11 PA12 PA13 VSS_2 VDD_2 PA14 PA15 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 "
    "VSS_3 VDD_3"
).split()

# Each tuple is (I2C SCL, I2C SDA, UART TX, UART RX), by physical package pin.
REVISIONS = {
    "rev-a": (42, 43, 30, 31),
    "rev-b": (45, 46, 30, 31),
    "conflict": (42, 43, 42, 43),
    "usart2": (45, 46, 12, 13),
}


def make_design(revision: str) -> dict:
    scl, sda, tx, rx = REVISIONS[revision]
    parts = []
    place = {}
    wires = []

    def draw(ref, title, fields, nets, origin, footprint=None):
        pins = []
        for number, label in fields:
            pins.append(f"{number}:{label}")
        symbol = {"name": title, "designator": ref[0], "pins": pins}
        part = {"id": ref, "name": title, "symbol": symbol,
                "pins": {str(number): nets.get(number, "NC") for number, *_ in fields}}
        if footprint:
            part["footprint"] = footprint
        parts.append(part)
        place[ref] = [*origin, 0]

    mcu_pins = list(enumerate(PIN_NAMES, 1))
    bus_nets = {scl: "SENSOR_CLK", sda: "SENSOR_DATA"}
    tx_net = bus_nets.get(tx, "DEBUG_TX")
    rx_net = bus_nets.get(rx, "DEBUG_RX")
    nets = {1: "3V3", 8: "GND", 9: "3V3", 23: "GND", 24: "3V3", 35: "GND",
            36: "3V3", 47: "GND", 48: "3V3", 44: "GND", 7: "NRST", 34: "SWDIO",
            37: "SWCLK", **bus_nets, tx: tx_net, rx: rx_net}
    draw("U1", "STM32F103C8T6", mcu_pins, nets, (360, 400), {"auto": "LQFP48"})

    def connector(ref, title, signals, y):
        fields = [(i, label) for i, (label, _) in enumerate(signals, 1)]
        draw(ref, title, fields, {i: net for i, (_, net) in enumerate(signals, 1)},
             (760, y), {"auto": f"HDR{len(signals)}"})

    connector("J1", "I2C sensor", [("SCL", "SENSOR_CLK"), ("SDA", "SENSOR_DATA"),
                                    ("3V3", "3V3"), ("GND", "GND")], 630)
    connector("J2", "Debug UART", [("MCU_TX", tx_net), ("MCU_RX", rx_net), ("GND", "GND")], 470)
    connector("J3", "SWD", [("VTref", "3V3"), ("DIO", "SWDIO"), ("CLK", "SWCLK"),
                             ("NRST", "NRST"), ("GND", "GND")], 330)
    for ref, symbol, footprint, value, net1, net2, x, y in [
        ("R1", "RES", "R0603", "4.7k", "3V3", "SENSOR_CLK", 1030, 630),
        ("R2", "RES", "R0603", "4.7k", "3V3", "SENSOR_DATA", 1030, 520),
        ("C1", "CAP", "C0603", "100n", "3V3", "GND", 1030, 420),
    ]:
        parts.append({"id": ref, "symbol": symbol, "footprint": footprint, "value": value,
                      "pins": {"1": net1, "2": net2}})
        place[ref] = [x, y, 0]
    return {"name": "F103-" + revision, "sheet": "Interfaces", "parts": parts,
            "sch": {"place": place, "wires": wires, "flags": [], "ports": []}, "pcb": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new or empty directory")
    args = parser.parse_args()
    sdk = args.sdk.resolve()
    root = args.out.resolve()
    if root.exists() and any(root.iterdir()):
        parser.error("use a new or empty output directory")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        for name in REVISIONS:
            design = Path(scratch) / f"{name}.json"
            circuit = make_design(name)
            design.write_text(json.dumps(circuit), encoding="utf8")
            geometry = subprocess.check_output(
                ["node", str(sdk / "scripts/build.js"), "--design", str(design),
                 "--dir", str(root / name), "--geometry"])
            for part in json.loads(geometry)["parts"]:
                for pin in part["pins"]:
                    if pin["net"] == "NC":
                        continue
                    x, y = pin["sheetAt"]
                    length = -50 if pin["rotation"] == 0 else 50
                    end = [x + length, y]
                    net = pin["net"]
                    if net in ("3V3", "GND"):
                        circuit["sch"]["flags"].append(
                            {"at": end, "net": net, "kind": "down" if net == "GND" else "up"})
                    else:
                        circuit["sch"]["ports"].append({"at": end, "net": net, "kind": "BI"})
                    circuit["sch"]["wires"].append(
                        {"net": pin["net"], "points": [[x, y], end]})
            design.write_text(json.dumps(circuit), encoding="utf8")
            subprocess.run(["node", str(sdk / "scripts/build.js"), "--design", str(design),
                            "--dir", str(root / name), "--schematic-only",
                            "--report", str(Path(scratch) / f"{name}-build.json")], check=True)
            subprocess.run(["node", str(sdk / "scripts/netlist.js"), "--dir", str(root / name),
                            "--design", str(design), "--audit", str(Path(scratch) / "audit.json")], check=True)
            audit = json.loads((Path(scratch) / "audit.json").read_text(encoding="utf8"))
            if not audit["mechanical"]["ok"]:
                raise RuntimeError(f"{name} failed the source-to-netlist check")


if __name__ == "__main__":
    main()
