"""Local, participant-operated trial. No network, USB, firmware writes or submissions."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CASES = {"1": "rev-b", "2": "usart2", "3": "conflict"}
LOCKS = {"0": "", "1": "uart-instance", "2": "uart-pins", "3": "i2c-pins"}


def now():
    return datetime.now(timezone.utc).isoformat()


def answer(question, choices=None):
    while True:
        value = input(question + "  ").strip()
        if value and (choices is None or value in list(choices)):
            return value
        print("请填写有效选项或说明。")


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def revision():
    if (ROOT / ".git").exists() and shutil.which("git"):
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, timeout=10)
        if not proc.returncode:
            return proc.stdout.decode("ascii").strip()
    return None


def trial(out, automated=False):
    out.mkdir(parents=True, exist_ok=False)
    print("离线试用 · 两份工程的接线与保留要求。仅写入本地新目录。")
    print("程序不会上传内容，请勿输入身份信息、联系方式或未公开的设计。")
    started = time.monotonic()
    who = "自动测试" if automated else {
        "1": "本人或团队", "2": "首次独立试用（自述）", "3": "在指导下试用"
    }[answer("身份　1 本人或团队　2 首次独立试用　3 有人协助", "123")]
    case = CASES[answer("从 A 版改到哪份工程？　1 rev-b　2 usart2　3 conflict", CASES)]
    lock = LOCKS[answer("保留哪项？　0 无　1 串口编号　2 串口引脚　3 I²C 引脚", LOCKS)]
    before = {"participant": who, "git_head": revision(), "os": platform.system(),
              "python": platform.python_version(), "case": case, "keep": lock,
              "prediction": answer("运行前先判断能否迁移，并写下依据或疑问。"),
              "saved_at_utc": now(), "preparation_seconds": round(time.monotonic()-started, 3)}
    save(out / "before.json", before)
    start = time.monotonic()
    from boardbringup.core import DEFAULT, observe, solve, with_revision

    def read(name):
        path, = (ROOT / "examples" / name).glob("*.eprj3")
        return observe(path, DEFAULT)

    facts = with_revision(read(case), read("rev-a"), [lock] if lock else [])
    decision = solve(facts)
    seconds = round(time.monotonic() - start, 3)
    label = "允许迁移" if decision["status"] == "ready" else "停止生成"
    print(label, decision["i2c"], decision["uart"])
    for key, row in facts["roles"].items():
        print(key.upper(), row["endpoint"], "→", row["mcu_pin"], row["pad"])
    for fault in decision["faults"]:
        print(fault)
    save(out / "result.json", {"decision": decision, "revision": facts["revision"],
                               "engine_seconds": seconds, "completed_at_utc": now()})
    feedback = {
        "before_sha256": hashlib.sha256((out / "before.json").read_bytes()).hexdigest(),
        "result_sha256": hashlib.sha256((out / "result.json").read_bytes()).hexdigest(),
        "understanding": answer("你的判断与实测是否一致？哪些信息让你得出结论？"),
        "difficulty": answer("哪一步最容易卡住？没有可写“无”。"),
        "consent": "未授权公开", "submitted_locally_at_utc": now(),
        "total_seconds": round(time.monotonic() - started, 3),
    }
    save(out / "feedback.json", feedback)
    print("本地已保存 before.json、result.json、feedback.json。无上传。")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="new local folder")
    args = ap.parse_args()
    if not shutil.which("node"):
        raise SystemExit("请安装 Node.js 18 或更新版本。")
    if args.out.exists():
        raise SystemExit("目录已存在，请换一个新目录。")
    sys.path.insert(0, str(ROOT))
    trial(args.out)


if __name__ == "__main__":
    main()
