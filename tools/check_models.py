"""Run one actual provider/model against each public input and save validated replies."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from boardbringup.core import DEFAULT, observe
from boardbringup.model import ask_codex
from boardbringup.ollama_provider import ask_ollama

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--provider", choices=("codex","ollama"), default="codex")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", type=Path, required=True, help="new directory")
    ap.add_argument("--jobs", type=int, choices=(1,2), default=1)
    args = ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)

    def measure(case):
        index = next((ROOT/"examples"/case).glob("*.eprj3"))
        facts = observe(index, DEFAULT)
        operation = ask_ollama if args.provider == "ollama" else ask_codex
        plan, rec = operation(facts, args.model)
        rec["validated_at_utc"] = datetime.now(timezone.utc).isoformat()
        (args.out/(case+".json")).write_bytes((json.dumps(rec,ensure_ascii=False,indent=2)+"\n").encode())
        print(case,plan["status"],plan["i2c"],plan["uart"],flush=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(measure, ("rev-a","rev-b","conflict","usart2")))


if __name__ == "__main__":
    main()
