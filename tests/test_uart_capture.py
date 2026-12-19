"""Offline protocol checks and byte-level validation of the recorded B-board session."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from tools import bench_serial

ROOT = Path(__file__).resolve().parents[1]
BANNER = b"F103 READY 115200; ? or Pxx\r\n"
ROUND = [("tx", b"?"), ("rx", b"F103 READY\r\n"), ("tx", b"P3C"), ("rx", b"ACK\r\n")]


class RecorderTests(unittest.TestCase):
    def replay(self, responses, rounds):
        # No system COM port or USB device is touched by this test.
        pending = list(responses)
        sent = []

        class Port:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def reset_input_buffer(self):
                pass

            def write(self, data):
                sent.append(data)
                return len(data)

            def readline(self, size):
                return pending.pop(0)

        fake = types.SimpleNamespace(Serial=Port, SerialException=OSError)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "test.json"
            image = Path(tmp) / "fixture.bin"
            image.write_bytes(b"local protocol fixture")
            argv = ["bench_serial", "--port", "test", "--image", str(image), "--address", "0x3c",
                    "--expect", "ACK", "--out", str(output), "--rounds", str(rounds), "--wait-boot"]
            with patch.dict(sys.modules, serial=fake), patch.object(sys, "argv", argv), \
                    patch.object(bench_serial.time, "sleep"), redirect_stderr(io.StringIO()), \
                    redirect_stdout(io.StringIO()):
                status = bench_serial.main()
            self.assertEqual(pending, [])
            return status, sent, json.loads(output.read_text(encoding="utf8"))

    def test_listens_for_boot_before_first_write(self):
        status, sent, trace = self.replay([BANNER] + [b"F103 READY\r\n", b"ACK\r\n"] * 2, 2)
        self.assertEqual(status, 0)
        self.assertEqual(sent, [b"?", b"P3C"] * 2)
        self.assertEqual(trace["events"][0]["direction"], "rx")
        self.assertEqual(trace["completed_rounds"], 2)
        self.assertTrue(trace["passed"])

    def test_later_bus_error_invalidates_the_run(self):
        responses = [BANNER, b"F103 READY\r\n", b"ACK\r\n", b"F103 READY\r\n", b"BUS ERROR\r\n"]
        status, sent, trace = self.replay(responses, 3)
        self.assertEqual(status, 1)
        self.assertEqual(sent, [b"?", b"P3C"] * 2)
        self.assertEqual(trace["completed_rounds"], 1)
        self.assertEqual(trace["i2c"], "BUS ERROR")
        self.assertFalse(trace["passed"])

    def test_public_capture_matches_b_readback_and_protocol(self):
        directory = ROOT / "evidence/hardware"
        data = json.loads((directory / "uart-b.json").read_text(encoding="utf8"))
        builds = json.loads((directory / "builds.json").read_text(encoding="utf8"))
        self.assertEqual(data["selected_bin_sha256"], builds["firmware"]["B"]["readback_image_sha256"])
        self.assertEqual((data["baud"], data["address"]), (115200, "0x3c"))
        self.assertEqual((data["requested_rounds"], data["completed_rounds"]), (20, 20))
        self.assertTrue(data["wait_boot"] and data["passed"])
        self.assertEqual([(e["direction"], bytes.fromhex(e["bytes_hex"])) for e in data["events"]],
                         [("rx", BANNER)] + ROUND * 20)
        times = [e["t_seconds"] for e in data["events"]]
        self.assertEqual(times, sorted(times))
        for e in data["events"]:
            self.assertEqual(e["text"].encode("ascii"), bytes.fromhex(e["bytes_hex"]))
