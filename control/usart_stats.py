#!/usr/bin/env python3
"""Cita NDJSON sa STM32 UART i prikazuje statistiku zastite.

    python control/usart_stats.py COM5
    python control/usart_stats.py COM5 --json
"""

from __future__ import annotations

import argparse
import json
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="USART statistika STM32 filtera")
    parser.add_argument("port", help="npr. COM5")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--json", action="store_true", help="samo sirovi NDJSON na stdout")
    args = parser.parse_args()

    try:
        import serial
    except ImportError:
        print("pip install pyserial", file=sys.stderr)
        return 1

    ser = serial.Serial(args.port, args.baud, timeout=1)
    print(f"Citanje {args.port} @ {args.baud}. Ctrl+C za stop.", file=sys.stderr)

    last_stats: dict | None = None
    try:
        while True:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if args.json:
                print(line, flush=True)
                continue
            et = ev.get("type", "event")
            if et == "stats":
                last_stats = ev
                lock = ev.get("lock", {})
                cam = ev.get("cam", {})
                print(
                    f"[{ev.get('ts')}] STAT lock rx={lock.get('rx')} fwd={lock.get('fwd')} "
                    f"rep={lock.get('rep')} unauth={lock.get('unauth')} | "
                    f"cam rx={cam.get('rx')} fwd={cam.get('fwd')} nows={cam.get('nows')} "
                    f"| blk={ev.get('blk')}",
                    flush=True,
                )
            elif et == "block":
                print(
                    f"[{ev.get('ts')}] BLOCK {ev.get('dev')} reason={ev.get('reason')} "
                    f"src={ev.get('src')} info={ev.get('info')} blk={ev.get('blk')}",
                    flush=True,
                )
            elif et == "event":
                print(
                    f"[{ev.get('ts')}] {ev.get('dev')} {ev.get('op')} "
                    f"reason={ev.get('reason')} src={ev.get('src')} "
                    f"fwd={ev.get('fwd')} rx={ev.get('rx')}",
                    flush=True,
                )
            else:
                print(f"[{ev.get('ts')}] INFO {ev.get('dev')}: {ev.get('info')}", flush=True)
    except KeyboardInterrupt:
        if last_stats and not args.json:
            print("\nPoslednji stats:", json.dumps(last_stats), file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
