"""Regression checks exercise real .eprj3 geometry, compiler and Thumb execution."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from boardbringup.core import DEFAULT, BoardError, observe, solve, validate_proposal
from boardbringup.firmware import build_tree, deliver, sha
from boardbringup.verify import verify
from boardbringup.model import make_prompt, RejectedProposal, run_validated

ROOT = Path(__file__).resolve().parents[1]


def index(name):
    return next((ROOT / "examples" / name).glob("*.eprj3"))


def read(name):
    return observe(index(name), DEFAULT)


class InterfaceTests(unittest.TestCase):
    def test_contract_from_electrical_connectivity(self):
        expected = {"rev-a": ["42","43","30","31"], "rev-b": ["45","46","30","31"],
                    "usart2": ["45","46","12","13"], "conflict": ["42","43","42","43"]}
        for name, nums in expected.items():
            with self.subTest(name=name):
                facts = read(name)
                self.assertEqual([r["mcu_pin"] for r in facts["roles"].values()], ["U1."+n for n in nums])
                self.assertGreater(facts["source"]["wire_count"], 25)

    def test_missing_endpoint_and_false_package_are_rejected(self):
        with self.assertRaisesRegex(BoardError, r"J9.1"):
            observe(index("rev-b"), dict(DEFAULT, scl="J9.1"))
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "board"
            shutil.copytree(index("rev-b").parent, copy)
            page = next(copy.rglob("*.esch2"))
            raw = page.read_bytes()
            page.write_bytes(raw.replace(b"STM32F103C8T6", b"STM32F103RBT6"))
            with self.assertRaisesRegex(BoardError, "identity"):
                observe(next(copy.glob("*.eprj3")), DEFAULT)

    def test_move_one_wire_while_keeping_net_names_and_project_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "unseen"
            shutil.copytree(index("rev-a").parent, copy)
            page = next(copy.rglob("*.esch2"))
            # The MCU-side endpoint of SENSOR_CLK is at (415,485) on this published page.
            old = b'"startX":415,"startY":485,"endX":465,"endY":485'
            raw = page.read_bytes()
            self.assertEqual(raw.count(old), 1)
            page.write_bytes(raw.replace(old, old.replace(b"415", b"421", 1)))
            with self.assertRaisesRegex(BoardError, "SENSOR_CLK.*0 MCU pins"):
                observe(next(copy.glob("*.eprj3")), DEFAULT)

    def test_a_newer_wire_tombstone_wins_even_with_old_record_still_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "journal"
            shutil.copytree(index("rev-a").parent, copy)
            page = next(copy.rglob("*.esch2"))
            lines = page.read_text(encoding="utf8").splitlines()
            line = next(l for l in lines if '"startX":415,"startY":485,"endX":465' in l)
            h = json.loads(line.split("||",1)[0])
            h["ticket"] += 5000
            # Append under the selected page DOCHEAD, preserving its original wire version.
            header = next(l for l in lines if '"docType":"SCH_PAGE"' in l)
            with page.open("a",encoding="utf8") as f:
                f.write("\n"+header+"\n"+json.dumps(h,separators=(",",":"))+'||""|\n')
                f.write(line+"\n")  # physically last but logically older
            with self.assertRaisesRegex(BoardError,"0 MCU pins"):
                observe(next(copy.glob("*.eprj3")), DEFAULT)

    def test_conflict_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "old"
            out.mkdir()
            (out/"keep.me").write_text("working")
            run = subprocess.run([sys.executable, "-m", "boardbringup", "migrate", str(index("rev-a")),
                                  str(index("conflict")), "--out", str(out)], cwd=ROOT, capture_output=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            decision = json.loads(run.stdout)["decision"]
            self.assertEqual(decision["status"], "blocked")
            self.assertTrue(any("U1.42" in x and "J2.1" in x for x in decision["faults"]))
            self.assertEqual(list(out.iterdir()), [out/"keep.me"])
            self.assertEqual((out/"keep.me").read_text(), "working")

    def test_persistent_model_error_is_never_replaced_with_a_solver_answer(self):
        historical = json.loads((ROOT/"evidence/development/qwen-conflict-before-feedback.json").read_text(encoding="utf8"))
        prompts = []
        def replay_for_validator(prompt):
            prompts.append(prompt)
            return historical["response"]

        with self.assertRaises(RejectedProposal) as failure:
            run_validated(read("conflict"),{"test":"historical response replay"},replay_for_validator)
        self.assertEqual(len(prompts),2)
        self.assertIn("U1.42",prompts[1])
        self.assertEqual(failure.exception.record["validation"],"rejected")

    def test_cross_vendor_records_share_inputs_and_installed_implementation(self):
        archive = ROOT/"evidence/model"
        for name in ("rev-a","rev-b","conflict","usart2"):
            host=json.loads((archive/(name+".json")).read_text(encoding="utf8"))
            local=json.loads((archive/"qwen3-1.7b"/(name+".json")).read_text(encoding="utf8"))
            for key in ("sheet_sha256","prompt","implementation_sha256"):
                self.assertEqual(host[key],local[key])
            self.assertIn(local["validation"],("accepted","rejected"))
            if local["validation"]=="accepted":
                validate_proposal(local["response"],read(name))
            else:
                with self.assertRaises(BoardError):
                    validate_proposal(local["response"],read(name))

    def test_user_locked_uart_instance_changes_migration_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"U"
            run = subprocess.run([sys.executable,"-m","boardbringup","migrate",str(index("rev-a")),
                                  str(index("usart2")),"--keep","uart-instance","--out",str(dest)],
                                 cwd=ROOT,capture_output=True)
            self.assertEqual(run.returncode,1,run.stderr)
            decision = json.loads(run.stdout)["decision"]
            self.assertTrue(any("USART1 -> USART2" in f for f in decision["faults"]))
            self.assertFalse(dest.exists())

    def test_real_model_archives_match_current_inputs(self):
        for name in ("rev-a","rev-b","usart2","conflict"):
            data = json.loads((ROOT/"evidence/model"/(name+".json")).read_text(encoding="utf8"))
            facts = read(name)
            self.assertEqual(data["prompt"],make_prompt(facts))
            self.assertEqual(validate_proposal(data["response"], facts)["status"], solve(facts)["status"])
            broken = dict(data["response"], evidence={})
            with self.assertRaisesRegex(BoardError, "rejected"):
                validate_proposal(broken, facts)


class FirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.work.cleanup)
        cls.root = Path(cls.work.name)
        cls.facts = {n: read(n) for n in ("rev-a","rev-b","usart2")}
        a = cls.facts["rev-a"]
        for name, facts in cls.facts.items():
            deliver(cls.root/name, facts, solve(facts), previous=(a, solve(a)) if name != "rev-a" else None)

    def test_all_supported_boards_execute_to_application(self):
        for name in self.facts:
            report = verify(self.facts[name], self.root/name/"firmware.elf")
            self.assertTrue(report["passed"], report["failures"])
            self.assertGreater(len(report["mmio_writes"]), 15)
            self.assertEqual(sha(self.root/name/"app.c"), sha(self.root/"rev-a"/"app.c"))

    def test_old_image_compiles_but_fails_after_rewire(self):
        wrong = verify(self.facts["rev-b"], self.root/"rev-a"/"firmware.elf")
        self.assertFalse(wrong["passed"])
        self.assertIn("I2C pins inferred from AFIO", [x["check"] for x in wrong["failures"]])
        self.assertIn("BOARD_MAPR", (self.root/"rev-b"/"migration.patch").read_text())

    def test_migration_changes_the_bus_dma_and_interrupt_vector(self):
        wrong = verify(self.facts["usart2"], self.root/"rev-b"/"firmware.elf")
        failed = {x["check"] for x in wrong["failures"]}
        self.assertIn("DMA1 TX channel peripheral address", failed)
        self.assertIn("selected IRQ vector points to RX handler", failed)

    def test_a_newly_compiled_but_wrong_macro_is_rejected(self):
        bad = self.root / "altered"
        shutil.copytree(self.root/"rev-b", bad)
        p = bad/"board_config.h"
        before = p.read_text()
        after = before.replace("BOARD_MAPR 0x00000002u","BOARD_MAPR 0x00000000u")
        self.assertNotEqual(before, after)
        p.write_text(after)
        build_tree(bad)
        self.assertFalse(verify(self.facts["rev-b"], bad/"firmware.elf")["passed"])

    def test_new_build_cannot_overwrite_previous_output(self):
        out = self.root/"rev-a"
        before = sha(out/"firmware.elf")
        with self.assertRaisesRegex(BoardError,"exists"):
            deliver(out, self.facts["rev-b"], solve(self.facts["rev-b"]))
        self.assertEqual(sha(out/"firmware.elf"),before)


if __name__ == "__main__":
    unittest.main()
