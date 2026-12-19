"""Compare independent desktop Protel 2 exports against the packaged geometry reader."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from boardbringup.core import read_project

ROOT = Path(__file__).resolve().parents[1]
CASES = ("rev-a", "rev-b", "usart2", "conflict")
EXPORT = Path(__file__).with_name("native_export.js")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize(groups):
    """Fail closed on ambiguous endpoints, empty nets or repeated net names."""
    result, used = {}, set()
    for name, pins in groups:
        if not name or name in result or not pins:
            raise ValueError(f"empty or duplicate network: {name!r}")
        for pin in pins:
            if pin in used:
                raise ValueError(f"duplicate physical endpoint: {pin}")
            used.add(pin)
        result[name] = sorted(pins)
    if not result:
        raise ValueError("empty netlist")
    return dict(sorted(result.items()))


def parse_protel(data: bytes):
    """Only the named, physical-pin subset exported for the interface examples."""
    lines = iter(data.decode("utf-8-sig").splitlines())
    if next(lines, "") != "PROTEL NETLIST 2.0":
        raise ValueError("expected a Protel 2 netlist")
    groups = []
    for line in lines:
        if not line.strip():
            continue
        if line == "[":
            if not any(row == "]" for row in lines):
                raise ValueError("unterminated component")
            continue
        if line != "(":
            raise ValueError(f"unexpected record {line!r}")
        name, pins = next(lines, "").strip(), []
        for row in lines:
            if row == ")":
                break
            match = re.fullmatch(r"([A-Za-z]+\d+)-(\d+)(?:\s.*)?", row)
            if not match:
                raise ValueError(f"unexpected pin {row!r}")
            pins.append(".".join(match.groups()))
        else:
            raise ValueError("unterminated network")
        groups.append((name, pins))
    return normalize(groups)


def compare(project, data):
    native = parse_protel(data)
    reader = normalize((n["name"], [p["ref"] + "." + p["num"] for p in n["pins"]])
                       for n in project["nets"])
    diffs = [{"net": name, "desktop": native.get(name), "reader": reader.get(name)}
             for name in sorted(native.keys() | reader.keys()) if native.get(name) != reader.get(name)]
    return {"index": project["index"], "index_sha256": project["index_sha256"],
            "sheet": project["sheet"], "sheet_sha256": project["sheet_sha256"],
            "export_sha256": digest(data), "nets": len(native), "endpoints": sum(map(len, native.values())),
            "differences": diffs, "passed": not diffs}


def command(*args):
    p = subprocess.run(["lceda-pro", *args], capture_output=True, timeout=150,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    result = json.loads(p.stdout.decode("utf-8-sig"))
    if p.returncode or result.get("ok") is not True:
        raise RuntimeError(result.get("error", "EDA CLI failed"))
    return result["value"]


@contextmanager
def session(index=None):
    opts = ["--path", index.as_posix()] if index else []
    opened = command("open", "--headless", "true", *opts)
    sid = str(opened["sessionId"])
    try:
        if not opened["headless"] or (index and Path(opened["path"]).resolve() != index.resolve()):
            raise RuntimeError("unexpected CLI session")
        yield sid
    finally:
        result = command("session", "close", "--session", sid, "--destroy")
        if result.get("status") != "closed":
            raise RuntimeError("check CLI session state before continuing")


def desktop():
    mode = command("mode", "query")["mode"]
    if mode not in ("OFFLINE", "HALF_OFFLINE"):
        raise RuntimeError("use a desktop client with local project storage")
    with session() as sid:
        state = command("doctor")
        if not state["connected"] or not state["versionMatch"]:
            raise RuntimeError("editor/CLI version mismatch")
        roots = command("invoke", "--session", sid, "--code",
                        "return await eda.sys_FileSystem.getProjectsPaths();")
        if not roots or not Path(roots[0]).is_dir():
            raise RuntimeError("no local projects directory")
        return Path(roots[0]), state["bridgeVersion"]


def export(index, project, scratch):
    target = Path(scratch) / index.parent.name
    shutil.copytree(index.parent, target)
    copy = target / index.name
    sheet = target / project["file"]
    schematic, page = project["sheet"].split("/", 1)
    args = dict(project=index.stem, schematic=schematic, page=page)
    with session(copy) as sid:
        data = command("invoke", "--session", sid, "--timeout", "120000",
                       "--code-file", EXPORT.as_posix(), "--args", json.dumps(args))
    if any(data[k] != v for k, v in args.items()):
        raise RuntimeError("unexpected source document")
    if digest(sheet.read_bytes()) != project["sheet_sha256"] or digest(copy.read_bytes()) != project["index_sha256"]:
        raise RuntimeError("client changed source files; review before comparing")
    raw = data["content"].encode("utf8")
    if len(raw) != data["size"]:
        raise RuntimeError("incomplete export")
    return raw, data["version"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, help="new output folder for native desktop exports")
    mode.add_argument("--replay", type=Path, help="compare files from an existing export, offline")
    args = ap.parse_args()
    location = args.live or args.replay
    manifest = {"format": "Protel2", "cases": {}}
    if args.live:
        location.mkdir(exist_ok=False, parents=True)
        base, version = desktop()
        manifest["bridge_version"] = version
    else:
        saved = json.loads((location / "report.json").read_text(encoding="utf8"))
    for case in CASES:
        index, = (ROOT / "examples" / case).glob("*.eprj3")
        project = read_project(index)
        path = location / (case + ".net")
        if args.live:
            with tempfile.TemporaryDirectory(prefix="F103-review-", dir=base) as scratch:
                raw, editor = export(index, project, scratch)
            path.write_bytes(raw)
            if path.read_bytes() != raw:
                raise RuntimeError("file verification failed")
        else:
            raw = path.read_bytes()
        report = compare(project, raw)
        if args.live:
            report["editor"] = editor
        else:
            prior = saved["cases"][case]
            if any(prior.get(k) != v for k, v in report.items()):
                raise ValueError(f"{case}: archived digest or result mismatch: {report['differences']}")
        print(case, report["nets"], "nets,", report["endpoints"], "pins", report["differences"], flush=True)
        manifest["cases"][case] = report
    if args.live:
        (location / "report.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
    return 0 if all(row["passed"] for row in manifest["cases"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
