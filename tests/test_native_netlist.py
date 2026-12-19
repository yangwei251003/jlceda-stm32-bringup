"""Replay the independent verifier and exercise faults on a separate copy."""
import json
from pathlib import Path
import unittest

from boardbringup.core import read_project
from tools.native_netlist import CASES, compare, parse_protel

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/native"


class NativeNetlist(unittest.TestCase):
    def test_every_export_matches_its_page_and_manifest(self):
        report = json.loads((ARCHIVE / "report.json").read_text(encoding="utf8"))
        self.assertEqual(report["format"], "Protel2")
        self.assertEqual(set(report["cases"]), set(CASES))
        for name, prior in report["cases"].items():
            with self.subTest(case=name):
                project = read_project(next((ROOT / "examples" / name).glob("*.eprj3")))
                actual = compare(project, (ARCHIVE / (name + ".net")).read_bytes())
                self.assertTrue(actual["passed"], actual["differences"])
                self.assertEqual(actual, {key: prior[key] for key in actual})

    def test_wrong_pin_and_swapped_nets_fail_with_local_diagnostic(self):
        source = (ARCHIVE / "rev-a.net").read_bytes()
        project = read_project(ROOT / "examples/rev-a/F103-rev-a.eprj3")
        wrong = compare(project, source.replace(b"U1-42 ", b"U1-41 ", 1))
        self.assertFalse(wrong["passed"])
        self.assertEqual([row["net"] for row in wrong["differences"]], ["SENSOR_CLK"])
        self.assertIn("U1.41", wrong["differences"][0]["desktop"])
        self.assertIn("U1.42", wrong["differences"][0]["reader"])
        swapped = source.replace(b"DEBUG_TX ", b"TEMP_NET ").replace(
            b"DEBUG_RX ", b"DEBUG_TX ").replace(b"TEMP_NET ", b"DEBUG_RX ")
        self.assertEqual([d["net"] for d in compare(project, swapped)["differences"]],
                         ["DEBUG_RX", "DEBUG_TX"])

    def test_reject_ambiguous_and_incomplete_exports(self):
        source = (ARCHIVE / "rev-a.net").read_bytes()
        for bad in (source.replace(b"U1-42 ", b"U1-43 ", 1), b"PROTEL NETLIST 2.0\n",
                    source.replace(b"SWCLK ", b"SWDIO ", 1), b"unsupported",
                    source.rstrip()[:-1], source + b"\n[\nunclosed\n"):
            with self.assertRaises(ValueError):
                parse_protel(bad)
