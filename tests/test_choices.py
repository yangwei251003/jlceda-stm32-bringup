import copy
from pathlib import Path
import unittest

from boardbringup.core import BoardError, DEFAULT, observe
from boardbringup.model import (RejectedProposal, action_codes, action_options, choice_prompt,
                                decode_action, proposal_schema, run_validated, validate_choice)
from tools.check_image import audit, facts_for, read

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "evidence/continuity"


class ModelChoices(unittest.TestCase):
    def test_live_oled_migration_matches_readback_and_uart(self):
        build, report, trace = [read(PROOF / name) for name in ("build.json", "verify.json", "model-run.json")]
        facts = facts_for()
        self.assertTrue(all(audit(build, report, trace, facts).values()))
        for stage in (5, 6, 7, 8, 9):
            latest = read(PROOF / f"model-v{stage}.json")
            self.assertTrue(all(audit(build, report, latest, facts).values()))
        self.assertFalse(audit(dict(build, bin_sha256="0"*64), report, trace, facts)["same_image"])
        self.assertFalse(audit(build, dict(report, checks=[]), trace, facts)["startup"])
        self.assertEqual(facts["revision"]["previous_uart"], trace["response"]["uart"])
        changed = [line.split()[1] for line in (PROOF / "migration.patch").read_text().splitlines()
                   if line.startswith("+#define")]
        self.assertEqual(changed, ["BOARD_MAPR", "I2C_SCL_PIN", "I2C_SDA_PIN"])

    def test_lock_blocks_otherwise_legal_variant(self):
        facts = facts_for("usart2", "uart-instance")
        trace = read(PROOF / "locked.json")
        self.assertEqual(choice_prompt(facts, trace["protocol"]), trace["prompt"])
        decision = validate_choice(decode_action(trace["raw_replies"][-1], trace["protocol"]), facts)
        self.assertEqual(decision["status"], "blocked")
        self.assertEqual(decision["reason"], trace["verified_explanation"])
        self.assertIn("USART1 -> USART2", decision["faults"][0])

    def test_wrong_reason_blocks_good_mapping_and_both_replies_are_kept(self):
        facts = facts_for()
        good = read(PROOF / "model-run.json")["raw_replies"][-1]
        good.pop("reason")
        good["action"] = "D"
        bad = dict(good, action="X")
        with self.assertRaises(RejectedProposal) as result:
            run_validated(facts, {}, lambda _: bad, actions=True)
        self.assertEqual(result.exception.record["raw_replies"], [bad, bad])
        self.assertIn("status", result.exception.record["diagnostic"])
        for problem in (bad, {}, dict(good, action="unlisted"), dict(good, sheet_sha256="0"*64)):
            replies = iter([problem, good])
            decision, trace = run_validated(facts, {}, lambda _: next(replies), actions=True)
            self.assertEqual([x["validation"] for x in trace["attempts"]], ["rejected", "accepted"])
            self.assertEqual(trace["raw_replies"], [problem, good])
            hint = trace["attempts"][0]["feedback_to_model"]
            self.assertIn("I2C1_SCL", hint)
            self.assertIn("USART1_TX", hint)
            self.assertNotIn(action_codes()[good["action"]], hint)
            self.assertIn("U1.45(PB8)", decision["reason"])

    def test_schema_retains_impossible_options_and_unsupported_pairs_block(self):
        groups = []
        for case in ("rev-a", "rev-b", "conflict", "usart2"):
            facts = observe(next((ROOT / "examples" / case).glob("*.eprj3")), DEFAULT)
            groups.append(proposal_schema(facts)["properties"]["action"]["enum"])
        self.assertEqual(groups, [list(action_codes())] * 4)
        self.assertEqual(set(action_codes().values()), set(action_options()))
        self.assertEqual(len(groups[0]), 9)
        self.assertEqual(action_codes()["B"], "I2C1_PB6_PB7+USART1_PB6_PB7")
        invalid = copy.deepcopy(facts)
        invalid["roles"]["scl"], invalid["roles"]["sda"] = facts["roles"]["sda"], facts["roles"]["scl"]
        raw = dict(action="Y", sheet_sha256=facts["source"]["sheet_sha256"],
                   evidence={r: x["mcu_pin"] for r, x in invalid["roles"].items()})
        self.assertEqual(validate_choice(decode_action(raw), invalid)["status"], "blocked")
        with self.assertRaises(BoardError):
            validate_choice(decode_action(dict(raw, action="Z")), invalid)


    def test_correct_block_with_false_reason_is_not_a_pass(self):
        facts = facts_for("usart2", "uart-instance")
        raw = read(PROOF / "locked.json")["raw_replies"][-1]
        raw.pop("reason")
        raw["action"] = "X"
        with self.assertRaises(RejectedProposal) as result:
            run_validated(facts, {}, lambda _: raw, actions=True)
        self.assertIn("rationale", result.exception.record["diagnostic"])
        raw["action"] = "Z"
        decision, _ = run_validated(facts, {}, lambda _: raw, actions=True)
        self.assertEqual(decision["status"], "blocked")
