"""Verify one freshly generated OLED migration against previously recorded board evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from boardbringup.core import DEFAULT, observe, with_revision
from boardbringup.model import choice_prompt, decode_action, validate_choice
from boardbringup.verify import verify

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def facts_for(case="rev-b", lock="uart-pins"):
    def load(name):
        return observe(next((ROOT / "examples" / name).glob("*.eprj3")), DEFAULT)
    return with_revision(load(case), load("rev-a"), [lock])


def audit(build, result, trace, facts):
    hardware = ROOT / "evidence/hardware"
    b = read(hardware / "builds.json")["firmware"]["B"]
    uart = read(hardware / "uart-b.json")
    version = trace["protocol"]
    if version not in ("action-v4", "action-v5", "action-v6", "action-v7", "action-v8", "action-v9"):
        raise ValueError("unsupported trace protocol")
    proposal = decode_action(trace["raw_replies"][-1], version)
    decision = validate_choice(proposal, facts)
    return {
        "verified_choice": (decision["status"] == "ready" and trace["validation"] == "accepted"
                            and trace["prompt"] == choice_prompt(facts, version)
                            and trace["verified_explanation"] == decision["reason"]
                            and trace["response"] == proposal),
        "same_project": result["input_sha256"] == b["sheet_sha256"] == facts["source"]["sheet_sha256"],
        "same_profile": build["ssd1306_address_7bit"] == int(uart["address"], 16) == 0x3c,
        "startup": (result["passed"] and result["elf_sha256"] == build["elf_sha256"]
                    and len(result["checks"]) == b["startup_checks"]),
        "same_app": build["app_sha256"] == b["app_c_sha256"],
        "same_image": build["bin_sha256"] == b["bin_sha256"] == b["readback_image_sha256"]
                      == uart["selected_bin_sha256"],
        "uart": uart["passed"] and uart["completed_rounds"] == uart["requested_rounds"] == 20,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new model migration with --keep uart-pins --oled-ssd1306 0x3c")
    path = parser.parse_args().directory
    facts = facts_for()
    build = read(path / "build.json")
    result = verify(facts, path / "firmware.elf")
    checks = audit(build, result, read(path / "model-run.json"), facts)
    for name, key in (("firmware.bin", "bin_sha256"), ("app.c", "app_sha256")):
        checks[name] = hashlib.sha256((path / name).read_bytes()).hexdigest() == build[key]
    print(json.dumps(checks, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
