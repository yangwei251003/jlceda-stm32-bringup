"""Record actual 3.3 V UART replies from an identified F103 board that is already programmed."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def main():
    import serial
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", required=True)
    ap.add_argument("--image", type=Path, required=True, help="exact .bin used in the separately logged flash step")
    ap.add_argument("--address", type=lambda x:int(x,0), required=True, help="7-bit I2C address, e.g. 0x3c")
    ap.add_argument("--expect", choices=["ACK","NACK"], required=True)
    ap.add_argument("--out", type=Path, required=True, help="new evidence file")
    args = ap.parse_args()
    if not 8 <= args.address <= 0x77:
        ap.error("Use the documented address of the connected peripheral (0x08..0x77)")
    digest = hashlib.sha256(args.image.read_bytes()).hexdigest()
    result = {"utc":datetime.now(timezone.utc).isoformat(),"port":args.port,"baud":115200,
              "selected_bin_sha256":digest,"address":hex(args.address),"expect":args.expect,
              "events":[],"passed":False}
    start = time.monotonic()

    def event(direction, data):
        result["events"].append({"t_seconds":round(time.monotonic()-start,4),"direction":direction,
                                 "bytes_hex":data.hex(),"text":data.decode("ascii",errors="replace")})

    def exchange(port, request, answers):
        port.write(request)
        port.flush()
        event("tx",request)
        deadline = time.monotonic()+3
        while time.monotonic() < deadline:
            line = port.readline(192)
            if line:
                event("rx",line)
                word = line.strip().decode("ascii",errors="replace")
                if word in answers:
                    return word
        return "TIMEOUT"

    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf8") as file:
        try:
            with serial.Serial(args.port,115200,timeout=.3,write_timeout=1) as port:
                port.reset_input_buffer()
                ready = exchange(port,b"?",{"F103 READY"})
                result["uart"] = ready
                if ready == "F103 READY":
                    reply = exchange(port,f"P{args.address:02X}".encode(),{"ACK","NACK","BUS ERROR","BAD ADDRESS"})
                    result["i2c"] = reply
                    result["passed"] = reply == args.expect
        except serial.SerialException as exc:
            result["error"] = str(exc)
        json.dump(result,file,indent=2,ensure_ascii=False)
        file.write("\n")
    print(json.dumps({"passed":result["passed"],"uart":result.get("uart"),"i2c":result.get("i2c")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
