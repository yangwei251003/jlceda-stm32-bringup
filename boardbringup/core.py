"""Read a board and solve its interface constraints using the STM32F103x8 tables."""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
DEFAULT = {"mcu": "U1", "scl": "J1.1", "sda": "J1.2", "tx": "J2.1", "rx": "J2.2"}
ROLES = ("scl", "sda", "tx", "rx")

ST_DATA = HERE / "_st/STM32F103C(8-B)Tx.xml"
# AFIO remap groups from RM0008. Package positions and individual signals come from ST XML.
I2C = {"I2C1_PB6_PB7": ("PB6", "PB7"), "I2C1_PB8_PB9": ("PB8", "PB9")}
UART = {"USART1_PA9_PA10": ("PA9", "PA10"), "USART1_PB6_PB7": ("PB6", "PB7"),
        "USART2_PA2_PA3": ("PA2", "PA3")}


class BoardError(ValueError):
    """The input, toolchain or requested operation cannot be verified."""


def read_project(index: Path, sheet: str | None = None) -> dict:
    cmd = ["node", str(HERE / "_eda/read.cjs"), str(index)]
    if sheet:
        cmd.append(sheet)
    result = subprocess.run(cmd, capture_output=True, encoding="utf8", errors="replace", timeout=60)
    if result.returncode:
        raise BoardError(result.stderr.strip() or "EDA extraction failed")
    return json.loads(result.stdout)


def contract(path: Path | None) -> dict:
    if path is None:
        return dict(DEFAULT)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) != set(DEFAULT):
        raise BoardError("Contract requires mcu, scl, sda, tx, rx")
    if not all(isinstance(x, str) for x in data.values()):
        raise BoardError("Contract values must be component/pin identifiers")
    if len({data[r] for r in ROLES}) != len(ROLES):
        raise BoardError("Each connector endpoint must identify a distinct pin")
    if not re.fullmatch(r"[A-Za-z]+\d+", data["mcu"]) or any(
        not re.fullmatch(r"[A-Za-z]+\d+\.\d+", data[r]) for r in ROLES):
        raise BoardError("Example contract identifiers: U1, J1.1")
    return data


def observe(index: Path, assignment: dict, sheet: str | None = None) -> dict:
    eda = read_project(index, sheet)
    ref = assignment["mcu"]
    found = [p for p in eda["parts"] if p["ref"] == ref]
    if len(found) != 1:
        raise BoardError(f"Expected one MCU with designator {ref}, found {len(found)}")
    mcu = found[0]
    names = {mcu[k].strip().upper() for k in ("label", "device", "symbol")}
    if "STM32F103C8T6" not in names or any(n.startswith("STM32") and n != "STM32F103C8T6" for n in names):
        raise BoardError(f"Unverified device identity for {ref}: {sorted(names)}")
    if not re.match(r"^LQFP[-_ ]?48(?:$|[-_ ])", mcu["footprint"], re.I):
        raise BoardError(f"Unverified 48-pin footprint for {ref}: {mcu['footprint']}")
    raw_pins = ST_DATA.read_bytes()
    database = ET.fromstring(raw_pins)
    if database.get("Package") != "LQFP48" or database.get("RefName") != "STM32F103C(8-B)Tx":
        raise BoardError("Unexpected ST device data")
    package = {p.get("Position"): p for p in database.findall("{*}Pin")}
    facts = {}
    for role in ROLES:
        endpoint = assignment[role]
        connector, number = endpoint.split(".")
        matches = [net for net in eda["nets"] if any(
            pin["ref"] == connector and pin["num"] == number for pin in net["pins"])]
        if len(matches) != 1:
            raise BoardError(f"{role}: {endpoint} has {len(matches)} electrical nets")
        net = matches[0]
        mcupins = [p for p in net["pins"] if p["ref"] == ref]
        if len(mcupins) != 1:
            raise BoardError(f"{role}: {endpoint} on {net['name']} reaches {len(mcupins)} MCU pins")
        pin = mcupins[0]
        device_pin = package.get(pin["num"])
        pad = device_pin.get("Name") if device_pin is not None else None
        if not pad or pin["name"].upper().split("/")[0] != pad:
            raise BoardError(f"{role}: {ref}.{pin['num']} ({pin['name']}) outside verified pin data")
        facts[role] = {"endpoint": endpoint, "net": net["name"], "mcu_pin": ref+"."+pin["num"],
                       "pad": pad, "functions": sorted(s.get("Name") for s in device_pin.findall("{*}Signal")
                                                       if s.get("Name", "").startswith(("I2C","USART")))}
    # PC13 is package pin 2. Avoid a board LED override on a routed net.
    pc13_nets = [net["name"] for net in eda["nets"] if any(
        p["ref"] == ref and p["num"] == "2" for p in net["pins"])]
    return {"source": {k: eda[k] for k in ("index","sheet","file","index_sha256","sheet_sha256","wire_count")},
            "pc13_nets": pc13_nets,
            "device": mcu, "roles": facts, "st_data": {"file": ST_DATA.name,
            "package": database.get("Package"), "sha256": hashlib.sha256(raw_pins).hexdigest()}}


def with_revision(target: dict, previous: dict, keep: list[str]) -> dict:
    old = solve(previous)
    if old["status"] != "ready":
        raise BoardError("Previous revision does not provide a working reference configuration")
    return dict(target, revision={"old_sheet_sha256": previous["source"]["sheet_sha256"],
                                  "previous": {k: previous["roles"][k]["pad"] for k in ROLES},
                                  "previous_uart": old["uart"], "keep": sorted(set(keep))})


def solve(facts: dict) -> dict:
    roles = facts["roles"]
    faults = []
    occupied = {}
    for role in ROLES:
        row = roles[role]
        pin = row["mcu_pin"]
        if pin in occupied:
            prior = occupied[pin]
            faults.append(f"{roles[prior]['endpoint']} ({prior}) and {row['endpoint']} ({role}) share {pin} {row['pad']}")
        else:
            occupied[pin] = role

    def mux(table, first, second):
        pins = (roles[first]["pad"], roles[second]["pad"])
        for name, pair in table.items():
            peripheral = name.split("_")[0]
            signals = (peripheral+"_"+first.upper(), peripheral+"_"+second.upper())
            if pins == pair and all(signal in roles[role]["functions"]
                                    for signal, role in zip(signals, (first, second))):
                return name
        faults.append(f"No supported {first}/{second} function on {'/'.join(pins)}")
        return ""

    i2c = mux(I2C, "scl", "sda")
    uart = mux(UART, "tx", "rx")
    baseline = facts.get("revision", {})
    for constraint in baseline.get("keep", []):
        if constraint == "uart-instance":
            old_unit = baseline["previous_uart"].split("_")[0]
            new_unit = uart.split("_")[0]
            if old_unit != new_unit:
                faults.append(f"Locked uart-instance: {old_unit} -> {new_unit or 'unavailable'} on this wiring")
            continue
        channels = ("scl","sda") if constraint == "i2c-pins" else ("tx","rx")
        for role in channels:
            was, now = baseline["previous"][role], roles[role]["pad"]
            if was != now:
                faults.append(f"Locked {constraint}: {role} {was} -> {now} on {roles[role]['endpoint']}")
    return {"status": "blocked" if faults else "ready", "i2c": "" if faults else i2c,
            "uart": "" if faults else uart, "faults": faults,
            "evidence": {r: roles[r]["mcu_pin"] for r in ROLES},
            "sheet_sha256": facts["source"]["sheet_sha256"]}


def validate_proposal(proposal: dict, facts: dict) -> dict:
    expected = solve(facts)
    for key in ("status", "i2c", "uart", "evidence", "sheet_sha256"):
        if proposal.get(key) != expected[key]:
            raise BoardError(f"Model proposal rejected on {key}: expected {expected[key]!r}, got {proposal.get(key)!r}")
    if not isinstance(proposal.get("reason"), str) or not proposal["reason"].strip():
        raise BoardError("Model proposal needs an engineering rationale")
    return dict(expected, reason=proposal["reason"], provenance="validated-model")
