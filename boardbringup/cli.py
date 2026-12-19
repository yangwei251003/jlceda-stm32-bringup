"""Command-line entry points for the skill and for deterministic reproduction."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .core import BoardError, contract, observe, read_project, solve, with_revision
from .firmware import deliver
from .model import ask_codex
from .ollama_provider import ask_ollama
from .verify import verify


def output(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(prog="boardbringup")
    subs = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "plan", "build", "migrate", "verify"):
        sub = subs.add_parser(name)
        if name == "migrate":
            sub.add_argument("before", type=Path, help="previous revision .eprj3")
            sub.add_argument("--keep",action="append",choices=["uart-instance","uart-pins","i2c-pins"],default=[],
                             help="require this property to stay unchanged from the old board; repeatable")
            sub.add_argument("--before-sheet", help="select schematic/page for previous revision")
        sub.add_argument("project", type=Path, help="target .eprj3")
        sub.add_argument("--sheet", help="select schematic/page from project index")
        if name != "inspect":
            sub.add_argument("--contract", type=Path, help="MCU, I2C and uart connector endpoints, JSON")
        if name == "verify":
            sub.add_argument("elf", type=Path)
        if name in ("plan", "build", "migrate"):
            sub.add_argument("--provider",choices=("codex","ollama"),default="codex")
            sub.add_argument("--model", metavar="MODEL_ID", help="make a fresh model call and validate the proposal")
        if name in ("build", "migrate"):
            sub.add_argument("--out", required=True, type=Path, help="new output directory")
            sub.add_argument("--pc13-led", action="store_true",
                             help="opt in to a confirmed active-low, current-limited PC13 board LED")
            sub.add_argument("--probe-address", type=lambda value: int(value, 0),
                             help="with --pc13-led, probe one known 7-bit I2C address once at startup")
            sub.add_argument("--oled-ssd1306", type=lambda value: int(value, 0), metavar="ADDRESS",
                             help="drive a 128x64 SSD1306 at 0x3c or 0x3d instead of the LED probe")
    args = parser.parse_args()
    if getattr(args, "probe_address", None) is not None:
        if not args.pc13_led or not 0x08 <= args.probe_address <= 0x77:
            parser.error("--probe-address needs --pc13-led and a 7-bit address in 0x08..0x77")
    try:
        if args.command == "inspect":
            output(read_project(args.project, args.sheet))
            return 0
        pins = contract(args.contract)
        facts = observe(args.project, pins, args.sheet)
        if args.command == "verify":
            report = verify(facts, args.elf)
            output(report)
            return 0 if report["passed"] else 1
        previous = None
        if args.command == "migrate":
            prior = observe(args.before, pins, args.before_sheet)
            facts = with_revision(facts, prior, args.keep)
            previous = prior, solve(prior)
        if args.model:
            decision, trace = (ask_ollama if args.provider == "ollama" else ask_codex)(facts, args.model)
        else:
            if args.provider != "codex":
                raise BoardError("--provider needs --model")
            decision, trace = dict(solve(facts), provenance="deterministic"), None
        if args.command == "plan" or decision["status"] == "blocked":
            output({"facts": facts, "decision": decision, "model_run": trace})
            return 0 if decision["status"] == "ready" else 1
        result = deliver(args.out, facts, decision, previous, trace,
                         pc13_led=args.pc13_led, probe_address=args.probe_address,
                         oled_address=args.oled_ssd1306)
        output({k: result[k] for k in ("output","decision","build")} | {"verified": result["verify"]["passed"]})
        return 0
    except (BoardError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"boardbringup: {exc}", file=sys.stderr)
        return 2
