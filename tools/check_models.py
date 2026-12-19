"""Run one actual provider/model against each public input and save validated replies."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from boardbringup.core import DEFAULT, HERE, observe
from boardbringup.model import ask_codex, RejectedProposal
from boardbringup.ollama_provider import ask_ollama

ROOT = Path(__file__).resolve().parents[1]


def implementation_sha256():
    # Bind benchmarks to the actual installed implementation, including the readers
    # and vendor data. Use logical LF for text sources across Git checkout settings.
    h = hashlib.sha256()
    for file in sorted(HERE.rglob("*"), key=lambda p: p.relative_to(HERE).as_posix()):
        if file.is_file() and "__pycache__" not in file.parts:
            data = file.read_bytes().replace(b"\r\n", b"\n")
            name = file.relative_to(HERE).as_posix().encode()
            h.update(len(name).to_bytes(4,"big") + name + len(data).to_bytes(8,"big") + data)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--provider", choices=("codex","ollama"), default="codex")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", type=Path, required=True, help="new directory")
    ap.add_argument("--jobs", type=int, choices=(1,2), default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)

    implementation = implementation_sha256()

    def measure(case):
        index = next((ROOT/"examples"/case).glob("*.eprj3"))
        facts = observe(index, DEFAULT)
        operation = ask_ollama if args.provider == "ollama" else ask_codex
        try:
            plan, rec = operation(facts, args.model)
        except RejectedProposal as exc:
            rec = exc.record
            plan = {"status":"rejected","i2c":"","uart":""}
        rec["implementation_sha256"] = implementation
        rec["validated_at_utc"] = datetime.now(timezone.utc).isoformat()
        (args.out/(case+".json")).write_bytes((json.dumps(rec,ensure_ascii=False,indent=2)+"\n").encode())
        print(case,plan["status"],plan["i2c"],plan["uart"],flush=True)
        return rec["validation"] == "accepted"

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(measure, ("rev-a","rev-b","conflict","usart2")))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
