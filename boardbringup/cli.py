"""Command-line entry points for the skill and for deterministic reproduction."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .core import BoardError, contract, observe, read_project, solve
from .firmware import deliver
from .model import ask_codex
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
            sub.add_argument("--before-sheet", help="select schematic/page for previous revision")
        sub.add_argument("project", type=Path, help="target .eprj3")
        sub.add_argument("--sheet", help="select schematic/page from project index")
        if name != "inspect":
            sub.add_argument("--contract", type=Path, help="MCU, I2C and uart connector endpoints, JSON")
        if name == "verify":
            sub.add_argument("elf", type=Path)
        if name in ("plan", "build", "migrate"):
            sub.add_argument("--model", metavar="MODEL_ID", help="make a fresh call to OpenAI Codex CLI and validate its proposal")
        if name in ("build", "migrate"):
            sub.add_argument("--out", required=True, type=Path, help="new output directory")
    args = parser.parse_args()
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
        if args.model:
            decision, trace = ask_codex(facts, args.model)
        else:
            decision, trace = dict(solve(facts), provenance="deterministic"), None
        if args.command == "plan" or decision["status"] == "blocked":
            output({"facts": facts, "decision": decision, "model_run": trace})
            return 0 if decision["status"] == "ready" else 1
        previous = None
        if args.command == "migrate":
            prior = observe(args.before, pins, args.before_sheet)
            previous = prior, solve(prior)
        result = deliver(args.out, facts, decision, previous, trace)
        output({k: result[k] for k in ("output","decision","build")} | {"verified": result["verify"]["passed"]})
        return 0
    except (BoardError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"boardbringup: {exc}", file=sys.stderr)
        return 2
