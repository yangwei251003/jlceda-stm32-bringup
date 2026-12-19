from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.tryout import trial


class Trial(unittest.TestCase):
    def test_before_is_written_first_and_trial_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            for option, lock, expected in (("1","0","ready"), ("2","1","blocked"), ("3","0","blocked")):
                out = Path(temp) / option
                replies = iter(["invalid", option, lock, "自动测试用例", "自动回归检查", "无"])

                def respond(question):
                    if "是否一致" in question:
                        self.assertTrue((out / "before.json").is_file())
                        self.assertTrue((out / "result.json").is_file())
                    return next(replies)

                with patch("builtins.input", side_effect=respond), redirect_stdout(io.StringIO()):
                    trial(out, automated=True)
                def load(name):
                    return json.loads((out / (name + ".json")).read_bytes())
                self.assertEqual(load("before")["participant"], "自动测试")
                self.assertEqual(load("result")["decision"]["status"], expected)
                for name in ("before","result"):
                    self.assertEqual(load("feedback")[name+"_sha256"],
                                     hashlib.sha256((out / (name + ".json")).read_bytes()).hexdigest())
                with self.assertRaises(FileExistsError):
                    trial(out, automated=True)
