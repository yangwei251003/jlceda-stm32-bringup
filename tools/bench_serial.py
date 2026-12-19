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
    ap.add_argument("--wait-boot", action="store_true",
                    help="open the port first and wait up to 15 seconds for a user-triggered reset")
    ap.add_argument("--rounds", type=int, default=1, help="stop on first failure (default: 1 round)")
    args = ap.parse_args()
    if args.rounds < 1:
        ap.error("--rounds must be positive")
    if not 8 <= args.address <= 0x77:
        ap.error("Use the documented address of the connected peripheral (0x08..0x77)")
    digest = hashlib.sha256(args.image.read_bytes()).hexdigest()
    result = {"utc":datetime.now(timezone.utc).isoformat(),"port":args.port,"baud":115200,
              "selected_bin_sha256":digest,"address":hex(args.address),"expect":args.expect,
              "requested_rounds":args.rounds,"completed_rounds":0,"wait_boot":args.wait_boot,
              "events":[],"passed":False}
    start = time.perf_counter()

    def event(direction, data):
        result["events"].append({"t_seconds":round(time.perf_counter()-start,4),"direction":direction,
                                 "bytes_hex":data.hex(),"text":data.decode("ascii",errors="replace")})

    def exchange(port, request, answers, timeout=3):
        if request is not None:
            if port.write(request) != len(request):
                raise serial.SerialTimeoutException("partial UART write")
            event("tx",request)
        deadline = time.perf_counter()+timeout
        while time.perf_counter() < deadline:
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
                if args.wait_boot:
                    print("Listening: reset the target now (15 s)", file=sys.stderr, flush=True)
                    banner = "F103 READY 115200; ? or Pxx"
                    result["boot"] = exchange(port, None, {banner}, timeout=15)
                    if result["boot"] != banner:
                        raise serial.SerialException("missing startup banner")
                    time.sleep(.8)  # let the OLED complete its power-on sequence
                for index in range(args.rounds):
                    if index:
                        time.sleep(.25)
                    result["uart"] = exchange(port, b"?", {"F103 READY"})
                    if result["uart"] != "F103 READY":
                        result.pop("i2c", None)
                        break
                    reply = exchange(port, f"P{args.address:02X}".encode(),
                                     {"ACK", "NACK", "BUS ERROR", "BAD ADDRESS"})
                    result["i2c"] = reply
                    if reply != args.expect:
                        break
                    result["completed_rounds"] += 1
                result["passed"] = result["completed_rounds"] == args.rounds
        except serial.SerialException as exc:
            result["error"] = str(exc)
        json.dump(result,file,indent=2,ensure_ascii=False)
        file.write("\n")
    print(json.dumps({k:result.get(k) for k in ("passed","boot","completed_rounds","uart","i2c")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
