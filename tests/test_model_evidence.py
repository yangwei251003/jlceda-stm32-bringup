"""Offline audit of provider archives. No model endpoint is called by these tests."""
from pathlib import Path
import unittest

from boardbringup.core import DEFAULT, BoardError, observe
from boardbringup.model import choice_prompt, decode_action, validate_choice
from tools.check_image import read
from tools.check_models import implementation_sha256
from tools.native_netlist import CASES

ROOT = Path(__file__).resolve().parents[1]


class CrossProviderTests(unittest.TestCase):
    def test_actions_and_rejections_against_engineering_evidence(self):
        base = ROOT / "evidence/model/v9"
        code = implementation_sha256()
        for case in CASES:
            facts = observe(next((ROOT / "examples" / case).glob("*.eprj3")), DEFAULT)
            for provider, name in (("openai","gpt-6.2-astra"), ("qwen3-1.7b","qwen3:1.7b")):
                with self.subTest(case=case, provider=provider):
                    rec = read(base / provider / (case + ".json"))
                    self.assertEqual(rec["implementation_sha256"], code)
                    self.assertEqual(rec["model_requested"], name)
                    self.assertEqual(rec["sheet_sha256"], facts["source"]["sheet_sha256"])
                    self.assertEqual(rec["prompt"], choice_prompt(facts))
                    self.assertEqual(rec["protocol"], "action-v9")
                    self.assertEqual(len(rec["attempts"]), len(rec["raw_replies"]))
                    self.assertIn(len(rec["attempts"]), (1,2))
                    self.assertEqual(rec["validation"], rec["attempts"][-1]["validation"])
                    # The published score refers to these measured archives only.
                    self.assertEqual(rec["validation"], "accepted")
                    retried = provider == "qwen3-1.7b" and case in ("rev-b", "usart2")
                    self.assertEqual([s["validation"] for s in rec["attempts"]],
                                     ["rejected", "accepted"] if retried else ["accepted"])
                    if provider == "qwen3-1.7b":
                        self.assertEqual(rec["think"], [False, True][:len(rec["attempts"])])
                    self.assertEqual(rec["response"], decode_action(rec["raw_replies"][-1]))
                    for raw, step in zip(rec["raw_replies"], rec["attempts"]):
                        if step["validation"] == "rejected":
                            with self.assertRaises(BoardError):
                                validate_choice(decode_action(raw), facts)
                            self.assertTrue(step["diagnostic"])
                        else:
                            self.assertEqual(step["validation"], "accepted")
                            result = validate_choice(decode_action(raw), facts)
                            self.assertEqual(result["reason"], rec["verified_explanation"])
                            self.assertEqual(result["status"], "blocked" if case=="conflict" else "ready")

    def test_previous_batch_identical_inputs_and_status(self):
        for version in ("v4", "v5", "v6", "v7", "v8"):
            self._audit_version(version)

    def _audit_version(self, version):
        base = ROOT / "evidence/model" / version
        for case in CASES:
            facts = observe(next((ROOT / "examples" / case).glob("*.eprj3")), DEFAULT)
            rows = [read(base / p / (case+".json")) for p in ("openai", "qwen3-1.7b")]
            self.assertEqual(rows[0]["implementation_sha256"], rows[1]["implementation_sha256"])
            for rec in rows:
                self.assertEqual(rec["prompt"], choice_prompt(facts, "action-"+version))
                self.assertEqual(rec["sheet_sha256"], facts["source"]["sheet_sha256"])
                for raw, step in zip(rec["raw_replies"], rec["attempts"]):
                    if step["validation"] == "accepted":
                        validate_choice(decode_action(raw, "action-"+version), facts)
                    else:
                        with self.assertRaises(BoardError):
                            validate_choice(decode_action(raw, "action-"+version), facts)

    def test_previous_shared_pin_failure_remains_rejected(self):
        rec = read(ROOT / "evidence/model/v4/qwen3-1.7b/conflict.json")
        facts = observe(next((ROOT / "examples/conflict").glob("*.eprj3")), DEFAULT)
        self.assertEqual(rec["validation"], "rejected")
        for raw in rec["raw_replies"]:
            with self.assertRaises(BoardError):
                validate_choice(decode_action(raw, "action-v4"), facts)
