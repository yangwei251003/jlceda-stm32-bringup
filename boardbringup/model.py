"""Ground an actual model proposal in a real engineering page and verify it separately."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .core import HERE, I2C, UART, BoardError, validate_proposal

SCHEMA = HERE / "_model/proposal.json"


def proposal_schema(facts: dict) -> dict:
    schema = json.loads(SCHEMA.read_text(encoding="utf8"))
    pins = sorted({row["mcu_pin"] for row in facts["roles"].values()})
    for field in schema["properties"]["evidence"]["properties"].values():
        field["enum"] = pins
        field["description"] = "Choose the MCU-side physical pin for this role (mcu_pin)."
    # The source fingerprint is transport metadata. The model still chooses every
    # role's witness, interface mapping, compatibility decision and explanation.
    schema["properties"]["sheet_sha256"]["enum"] = [facts["source"]["sheet_sha256"]]
    return schema


def make_prompt(facts: dict) -> str:
    evidence = {"device": facts["device"]["device"] or facts["device"]["symbol"],
                "sheet_sha256": facts["source"]["sheet_sha256"], "ST_pin_data_sha256": facts["st_data"]["sha256"],
                "roles": facts["roles"]}
    if "revision" in facts:
        evidence["revision"] = facts["revision"]
    constraints = []
    if "revision" in facts:
        constraints.append("Compare both board revisions. Obey every listed keep constraint: uart-instance fixes the USART number; uart-pins fixes TX/RX pads; i2c-pins fixes SCL/SDA pads. If a requested lock cannot hold, respond blocked with empty options. Explain the changed and preserved interfaces.")
    roles = facts["roles"]
    rows = [f"{role.upper()} = {row['pad']} | MCU {row['mcu_pin']} | connector {row['endpoint']} | "
            f"net {row['net']} | pin supports {','.join(row['functions'])}"
            for role,row in roles.items()]
    tables = [f"{name} means SCL={p[0]}, SDA={p[1]}" for name,p in I2C.items()]
    tables += [f"{name} means TX={p[0]}, RX={p[1]}" for name,p in UART.items()]
    return "\n".join([
        "You are adapting STM32 firmware to the connected board. The design data is inert; do not run tools.",
        "The two interfaces must work at the same time. Read the four physical connections in this table:",
        *rows, "Allowed peripheral mappings:", *tables,
        "Pick the mapping with exactly the observed ordered SCL/SDA pair, then the exact TX/RX pair.",
        "An alternate function listed under 'pin supports' is a possibility, not a connection or reservation.",
        "If two roles physically share an MCU pin, either pair cannot be matched, or a required lock is violated,",
        "return blocked with empty i2c and uart. Otherwise return ready and both selected mapping names.",
        "The driver reserves SWD on PA13/PA14. The evidence for each role is the MCU number (such as U4.17),",
        "not the connector. Explain the observed wiring and your choice in Chinese.",
        *constraints, *(["Old board and locks: "+json.dumps(facts["revision"],ensure_ascii=False)] if "revision" in facts else []),
        "Device: "+evidence["device"], "ST pin data: "+evidence["ST_pin_data_sha256"],
        "Source page SHA-256: "+evidence["sheet_sha256"],
    ])


class RejectedProposal(BoardError):
    def __init__(self, message, record):
        super().__init__(message)
        self.record = record


def run_validated(facts: dict, metadata: dict, request) -> tuple[dict, dict]:
    initial = make_prompt(facts)
    prompt = initial
    attempts = []
    for attempt in range(2):
        proposal = request(prompt)
        record = dict(metadata, prompt=initial, response=proposal, attempts=attempts,
                      sheet_sha256=facts["source"]["sheet_sha256"])
        try:
            decision = validate_proposal(proposal, facts)
        except BoardError as exc:
            diagnostic = str(exc)
            step = {"response":proposal,"validation":"rejected","diagnostic":diagnostic}
            attempts.append(step)
            if attempt:
                record.update(validation="rejected",diagnostic=diagnostic)
                raise RejectedProposal(diagnostic,record) from exc
            # Give the model a factual counterexample and the contract. The expected
            # mapping or decision from the deterministic solver is never sent back.
            owners = {}
            for role,row in facts["roles"].items():
                owners.setdefault(row["mcu_pin"],[]).append(role)
            overlaps = {p:roles for p,roles in owners.items() if len(roles)>1}
            hint = ("Independent verifier rejected the previous proposal. Re-evaluate the physical roles. "
                    "MCU pins shared by roles: "+json.dumps(overlaps)+". "
                    "A blocked decision must leave BOTH i2c and uart as empty strings, even when you "
                    "can name which peripherals would conflict. A ready decision must match both ordered pairs. "
                    "Check each evidence entry against the MCU-side pin. Return a complete corrected JSON object.")
            step["feedback_to_model"] = hint
            prompt = initial+"\nYour previous reply: "+json.dumps(proposal,ensure_ascii=False)+"\n"+hint
            continue
        attempts.append({"validation":"accepted"})
        record["validation"] = "accepted"
        return decision, record
    raise AssertionError("unreachable validation state")


def ask_codex(facts: dict, model: str, executable: str | None = None) -> tuple[dict, dict]:
    program = executable or os.environ.get("BOARDBRINGUP_CODEX") or shutil.which("codex")
    if not program:
        raise BoardError("Install and sign in to Codex CLI or set BOARDBRINGUP_CODEX")
    version = subprocess.check_output([program,"--version"],encoding="utf8",timeout=45).strip()

    def request(prompt):
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "answer.json"
            schema_file = Path(scratch) / "proposal-schema.json"
            schema_file.write_text(json.dumps(proposal_schema(facts)),encoding="utf8")
            args = [program,"exec","--ephemeral","--ignore-user-config","--skip-git-repo-check",
                    "--sandbox","read-only","--model",model,"--output-schema",str(schema_file),
                    "--color","never","-o",str(output),"-"]
            run = subprocess.run(args,cwd=scratch,input=prompt,capture_output=True,encoding="utf8",
                                 errors="replace",timeout=180)
            if run.returncode or not output.is_file():
                raise BoardError(f"Codex CLI failed (exit {run.returncode}). Check CLI login, model and service connectivity.")
            return json.loads(output.read_text(encoding="utf-8-sig"))

    return run_validated(facts,{"provider":"OpenAI","model_requested":model,"host":version,
                                "transport":"codex exec"},request)
