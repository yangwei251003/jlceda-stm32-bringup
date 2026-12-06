"""Judge's reproducible walkthrough. Every displayed observation comes from a new CLI run."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="new directory, relative to the current shell")
    ap.add_argument("--step", action="store_true", help="press Enter between live demonstration steps")
    ap.add_argument("--model", help="request an actual fresh model decision on the migration")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    a, b, conflict, variant = [next((ROOT/"examples"/p).glob("*.eprj3")) for p in
                               ("rev-a","rev-b","conflict","usart2")]
    log = out / "events.jsonl"
    start = time.monotonic()

    def emit(stage, kind, message):
        if args.step and stage > 1 and kind == "title":
            input("Enter to run the next step ... ")
        event = {"t": round(time.monotonic()-start, 3), "step": stage, "kind": kind, "text": message}
        with log.open("a", encoding="utf8") as file:
            file.write(json.dumps(event, ensure_ascii=False)+"\n")
        print(message, flush=True)

    def short(arg):
        if isinstance(arg, Path):
            if arg.is_relative_to(out):
                return "OUT/"+arg.relative_to(out).as_posix()
            if arg.is_relative_to(ROOT):
                return arg.relative_to(ROOT).as_posix()
        return str(arg)

    def run(stage, name, *argv, expect=0):
        emit(stage, "command", "boardbringup " + " ".join(short(x) for x in argv))
        process = subprocess.run([sys.executable,"-m","boardbringup",*map(str,argv)], cwd=ROOT,
                                 env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                 capture_output=True, encoding="utf8", timeout=240)
        if process.returncode != expect:
            raise RuntimeError(f"{name} exit {process.returncode}, expected {expect}. {process.stderr}")
        data = json.loads(process.stdout) if expect != 2 else {"diagnostic": process.stderr.strip()}
        if "output" in data:
            data["output"] = short(Path(data["output"]))
        (out/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        return data

    emit(1, "title", "初版接线与固件")
    first = run(1,"baseline-plan","plan",a)
    for r in ("scl","sda","tx","rx"):
        row = first["facts"]["roles"][r]
        emit(1,"row",f"{r.upper()}   {row['endpoint']} → {row['net']} → {row['mcu_pin']}  {row['pad']}")
    early = run(1,"baseline-build","build",a,"--out",out/"A")
    emit(1,"result","ARM GCC "+early["build"]["version"]+"    ELF "+early["build"]["elf_sha256"][:16])

    emit(2, "title", "换成 B 板，沿用刚编译的 A 板固件")
    bplan = run(2,"updated-plan","plan",b)
    for r in ("scl","sda"):
        row = bplan["facts"]["roles"][r]
        emit(2,"row",f"{r.upper()}   {row['endpoint']} → {row['mcu_pin']}  {row['pad']}")
    wrong = run(2,"old-on-new","verify",b,out/"A"/"firmware.elf",expect=1)
    fault = next(x for x in wrong["failures"] if x["check"]=="I2C pins inferred from AFIO")
    emit(2,"fail","固件实际 "+"/".join(fault["actual"])+"    板图需要 "+"/".join(fault["expected"]))
    emit(2,"row",f"{len(wrong['failures'])} 项校验定位失配，verify 退出码 1")

    emit(3, "title", "依据新板迁移，重新编译并执行 ARM 指令")
    option = ["--model",args.model] if args.model else []
    revised = run(3,"migration","migrate",a,b,"--out",out/"B",*option)
    if args.model:
        model = json.loads((out/"B/model-run.json").read_text(encoding="utf8"))
        emit(3,"row",f"{model['provider']}  {model['model_requested']}   {model['validation']}")
    emit(3,"row",revised["decision"]["i2c"]+"     "+revised["decision"]["uart"])
    cfg = (out/"B/migration.patch").read_text(encoding="utf8")
    changes = [s for s in cfg.splitlines() if s.startswith("+#define")]
    for line in changes:
        emit(3,"row",line)
    fixed = json.loads((out/"B/verify.json").read_text(encoding="utf8"))
    if not fixed["passed"] or early["build"]["app_sha256"] != revised["build"]["app_sha256"]:
        raise RuntimeError("Firmware migration acceptance failed")
    emit(3,"pass",f"复位执行到 app_main   {len(fixed['checks'])}/{len(fixed['checks'])} 项通过   应用源码散列一致")

    emit(4, "title", "把串口和 I²C 锁定在同一对物理引脚")
    stop = run(4,"conflict","migrate",a,conflict,"--out",out/"blocked",expect=1)
    for fault in stop["decision"]["faults"]:
        emit(4,"fail",fault)
    if (out/"blocked").exists():
        raise RuntimeError("Conflict unexpectedly produced an output directory")
    emit(4,"result","冲突分支退出码 1，输出目录未创建")

    emit(5, "title", "换成 USART2，追踪总线、DMA 与中断")
    alternate = run(5,"alternate-build","migrate",a,variant,"--out",out/"U")
    emit(5,"row",alternate["decision"]["uart"]+"     "+alternate["decision"]["i2c"])
    chgs = (out/"U/migration.patch").read_text(encoding="utf8")
    for line in chgs.splitlines():
        if line.startswith(("+#define UART_APB1_ENABLE","+#define UART_DMA_TX","+#define UART_IRQ")):
            emit(5,"row",line)
    ver = json.loads((out/"U/verify.json").read_text(encoding="utf8"))
    emit(5,"pass",f"检查通过 {len(ver['checks'])} 项。软验证范围为 ARM 启动指令与寄存器。")
    emit(6, "title", "保留原工程名和网络标签，现场断开一段线")
    copy = out / "edited"
    shutil.copytree(a.parent, copy)
    page = next(copy.rglob("*.esch2"))
    old = b'"startX":415,"startY":485,"endX":465,"endY":485'
    raw = page.read_bytes()
    if raw.count(old) != 1:
        raise RuntimeError("The published baseline geometry has changed")
    emit(6,"row","原理图副本   SENSOR_CLK 引脚侧线端 (415, 485) → (421, 485)")
    page.write_bytes(raw.replace(old,old.replace(b"415",b"421",1)))
    gap = run(6,"edited-input","plan",copy/a.name,expect=2)
    if "0 MCU pins" not in gap["diagnostic"]:
        raise RuntimeError(gap["diagnostic"])
    emit(6,"fail",gap["diagnostic"])
    emit(6,"result","同一工程名、同一网络标签，读取实际连线后返回无法定位。")
    summary = {"utc":datetime.now(timezone.utc).isoformat(), "positive_cases":3,"conflict_cases":1,
               "old_image_failed_checks":len(wrong["failures"]), "fixed_register_checks":len(fixed["checks"]),
               "app_sha256":revised["build"]["app_sha256"],"model":args.model,
               "event_log_sha256":hashlib.sha256(log.read_bytes()).hexdigest()}
    (out/"review.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
