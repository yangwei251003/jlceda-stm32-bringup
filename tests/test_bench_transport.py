"""Transport test on a Linux pseudo-terminal. It never counts as physical board evidence."""
import json
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix" and importlib.util.find_spec("serial"),
                     "requires a POSIX pseudo-terminal and the bench extra")
class TransportTests(unittest.TestCase):
    def test_uart_recorder_captures_bytes_and_rejects_wrong_ack(self):
        import pty
        import select

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            marker = work/"transport-test.bin"
            marker.write_bytes(b"pseudo-terminal fixture")
            master, slave = pty.openpty()
            self.addCleanup(os.close,master)
            self.addCleanup(os.close,slave)

            def device():
                # Keep this fixture local to the recorder's protocol test.
                if select.select([master],[],[],6)[0] and os.read(master,1) == b"?":
                    os.write(master,b"F103 READY\r\n")
                data = b""
                while len(data)<3 and select.select([master],[],[],3)[0]:
                    data += os.read(master,3-len(data))
                if data == b"P3C":
                    os.write(master,b"NACK\r\n")

            peer=threading.Thread(target=device,daemon=True)
            peer.start()
            path=work/"trace.json"
            run=subprocess.run([sys.executable,str(ROOT/"tools/bench_serial.py"),"--port",os.ttyname(slave),
                                "--image",str(marker),"--address","0x3c","--expect","ACK","--out",str(path)],
                               capture_output=True,timeout=12)
            peer.join(4)
            self.assertEqual(run.returncode,1,run.stderr)
            evidence=json.loads(path.read_text())
            self.assertEqual(evidence["uart"],"F103 READY")
            self.assertEqual(evidence["i2c"],"NACK")
            self.assertFalse(evidence["passed"])
