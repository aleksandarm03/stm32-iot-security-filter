#!/usr/bin/env python3
"""Web dashboard: cita STM32 USART NDJSON i prikazuje zastitu uzivo.

    python control/monitor/app.py
    python control/monitor/app.py COM5
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from collections import deque
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue

from flask import Flask, Response, jsonify, make_response, request, send_from_directory

import history
import report

HERE = Path(__file__).resolve().parent
MAX_EVENTS = 200
EMPTY_STATS = {
    "lock": {"rx": 0, "fwd": 0, "rep": 0, "unauth": 0, "parse": 0, "cnf": 0},
    "cam": {"rx": 0, "fwd": 0, "rep": 0, "unauth": 0, "nows": 0, "inc": 0, "cnf": 0},
    "blk": 0,
}

state_lock = threading.Lock()
push_q: Queue = Queue(maxsize=8)
uart_cmd_q: Queue = Queue(maxsize=8)
state: dict = {
    "connected": False,
    "port": "",
    "last_rx_iso": None,
    "last_raw": "",
    "error": "",
    "seq": 0,
    "resets": 0,
    "filter_up_ms": 0,
    "filter_on": True,
    "last_board_ts": None,
    "stats": deepcopy(EMPTY_STATS),
    "events": [],
    "history": {
        "total": 0,
        "blocked": 0,
        "allowed": 0,
        "attackers": 0,
        "last_block_iso": None,
    },
    "last_alert": None,
    "health": {
        "lock": {"last_ok": None, "last_fail": None, "ok_n": 0, "fail_n": 0},
        "camera": {"last_ok": None, "last_fail": None, "ok_n": 0, "fail_n": 0},
    },
}

app = Flask(__name__, static_folder=str(HERE / "static"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _snapshot() -> dict:
    with state_lock:
        return json.loads(json.dumps(state))


def _notify() -> None:
    try:
        push_q.put_nowait(_snapshot())
    except Exception:
        try:
            push_q.get_nowait()
        except Empty:
            pass
        try:
            push_q.put_nowait(_snapshot())
        except Exception:
            pass


def _empty_stats() -> dict:
    return deepcopy(EMPTY_STATS)


def _set_status(connected: bool, port: str = "", error: str = "") -> None:
    with state_lock:
        state["connected"] = connected
        if port:
            state["port"] = port
        state["error"] = error
        state["seq"] += 1
    _notify()


def reset_board(reason: str) -> None:
    with state_lock:
        state["resets"] += 1
        state["filter_up_ms"] = 0
        state["filter_on"] = True
        state["last_board_ts"] = 0
        state["stats"] = _empty_stats()
        ev = {
            "type": "info",
            "dev": "system",
            "info": f"HARD RESET ploče ({reason})",
            "ts": 0,
            "_recv": _now_iso(),
        }
        events = deque(state["events"], maxlen=MAX_EVENTS)
        events.appendleft(ev)
        state["events"] = list(events)
        state["seq"] += 1
        state["last_rx_iso"] = ev["_recv"]
    alert = history.persist(ev)
    with state_lock:
        state["history"] = history.summary()
        state["health"] = history.health()
        if alert:
            state["last_alert"] = alert
    _notify()


def list_serial_ports() -> list:
    from serial.tools import list_ports

    return list(list_ports.comports())


def find_stlink_port(preferred: str | None = None) -> str | None:
    ports = list_serial_ports()
    if preferred:
        want = preferred.upper()
        for p in ports:
            if p.device.upper() == want:
                return p.device
        # COM broj se ponekad promeni posle hard reset-a ST-LINK-a
        preferred = None

    scored: list[tuple[int, str]] = []
    for p in ports:
        blob = " ".join(
            str(x) for x in (p.device, p.description, p.manufacturer, p.hwid)
        ).lower()
        score = 0
        if any(k in blob for k in ("stlink", "st-link", "stmicro", "stm32")):
            score += 10
        if "virtual com" in blob or "usb serial" in blob:
            score += 3
        if p.device.upper().startswith("COM"):
            score += 1
        if score:
            scored.append((score, p.device))
    if scored:
        scored.sort(reverse=True)
        return scored[0][1]
    if len(ports) == 1:
        return ports[0].device
    return None


def _looks_like_boot(ev: dict) -> bool:
    info = str(ev.get("info") or "")
    if "startovanje" in info.lower():
        return True
    if "STM32 filter" in info and "start" in info.lower():
        return True
    ts = ev.get("ts")
    up = ev.get("up")
    prev = state.get("last_board_ts")
    if prev is not None and ts is not None:
        try:
            if int(prev) > 2000 and int(ts) < int(prev) - 1500:
                return True
        except (TypeError, ValueError):
            pass
    if prev is not None and up is not None:
        try:
            if int(state.get("filter_up_ms") or 0) > 2000 and int(up) + 1500 < int(
                state.get("filter_up_ms") or 0
            ):
                return True
        except (TypeError, ValueError):
            pass
    return False


def _apply_event_counters(ev: dict) -> None:
    st = state["stats"]
    dev = ev.get("dev")
    bucket = "lock" if dev == "lock" else "cam" if dev == "camera" else None
    if ev.get("blk") is not None:
        st["blk"] = int(ev["blk"])
    if bucket and ev.get("rx") is not None:
        st[bucket]["rx"] = int(ev["rx"])
    if bucket and ev.get("fwd_n") is not None:
        st[bucket]["fwd"] = int(ev["fwd_n"])
    if bucket and ev.get("rep") is not None:
        st[bucket]["rep"] = int(ev["rep"])
    if bucket and ev.get("unauth") is not None:
        st[bucket]["unauth"] = int(ev["unauth"])
    if bucket and ev.get("rx") is None:
        st[bucket]["rx"] = int(st[bucket].get("rx") or 0) + 1
        if ev.get("fwd") is True:
            st[bucket]["fwd"] = int(st[bucket].get("fwd") or 0) + 1
        if ev.get("replay") is True or ev.get("reason") == "replay":
            st[bucket]["rep"] = int(st[bucket].get("rep") or 0) + 1
            st["blk"] = int(st.get("blk") or 0) + 1
        if ev.get("reason") == "unauthorized_ip":
            st[bucket]["unauth"] = int(st[bucket].get("unauth") or 0) + 1
            st["blk"] = int(st.get("blk") or 0) + 1
        if ev.get("fwd") is False and ev.get("replay") is not True and ev.get("reason") not in (None, "ok"):
            if ev.get("reason") != "unauthorized_ip":
                st["blk"] = int(st.get("blk") or 0) + 1


def ingest(ev: dict, raw: str = "") -> None:
    if not isinstance(ev, dict):
        return
    ev = dict(ev)
    ev["_recv"] = _now_iso()
    et = ev.get("type")
    if not et:
        et = "event" if "op" in ev else "info"
    ev["type"] = et

    if ev.get("flt") is not None:
        try:
            with state_lock:
                state["filter_on"] = int(ev["flt"]) != 0
        except (TypeError, ValueError):
            pass
    info = str(ev.get("info") or "")
    if info == "filter_on":
        with state_lock:
            state["filter_on"] = True
    elif info == "filter_off":
        with state_lock:
            state["filter_on"] = False

    with state_lock:
        boot = _looks_like_boot(ev)
    if boot:
        reset_board("startovanje / ts se vratio")

    with state_lock:
        state["last_rx_iso"] = ev["_recv"]
        state["error"] = ""
        if raw:
            state["last_raw"] = raw[:240]
        if ev.get("ts") is not None:
            try:
                state["last_board_ts"] = int(ev["ts"])
            except (TypeError, ValueError):
                pass

        if et == "stats":
            lock = ev.get("lock") or {}
            cam = ev.get("cam") or {}
            if ev.get("up") is not None:
                state["filter_up_ms"] = int(ev["up"])
            elif ev.get("ts") is not None:
                state["filter_up_ms"] = int(ev["ts"])
            state["stats"] = {
                "lock": {
                    "rx": int(lock.get("rx") or 0),
                    "fwd": int(lock.get("fwd") or 0),
                    "rep": int(lock.get("rep") or 0),
                    "unauth": int(lock.get("unauth") or 0),
                    "parse": int(lock.get("parse") or 0),
                    "cnf": int(lock.get("cnf") or 0),
                },
                "cam": {
                    "rx": int(cam.get("rx") or 0),
                    "fwd": int(cam.get("fwd") or 0),
                    "rep": int(cam.get("rep") or 0),
                    "unauth": int(cam.get("unauth") or 0),
                    "nows": int(cam.get("nows") or 0),
                    "inc": int(cam.get("inc") or 0),
                    "cnf": int(cam.get("cnf") or 0),
                },
                "blk": int(ev.get("blk") or 0),
            }
        else:
            events = deque(state["events"], maxlen=MAX_EVENTS)
            events.appendleft(ev)
            state["events"] = list(events)
            _apply_event_counters(ev)

        state["seq"] += 1
    if et != "stats":
        try:
            alert = history.persist(ev, raw)
            with state_lock:
                state["history"] = history.summary()
                state["health"] = history.health()
                if alert:
                    state["last_alert"] = alert
        except Exception as exc:
            print(f"[monitor] history: {exc}", flush=True)
    _notify()


def serial_loop(preferred: str | None, baud: int) -> None:
    import serial
    from serial import SerialException

    was_open = False
    while True:
        port = find_stlink_port(preferred)
        if not port:
            _set_status(
                False,
                preferred or "",
                "Nema ST-LINK COM porta. Zatvori CubeIDE Serial / Tera Term / miniterm.",
            )
            time.sleep(1.5)
            continue

        ser = None
        try:
            ser = serial.Serial(
                port,
                baudrate=baud,
                timeout=0.2,
                write_timeout=0.2,
                dsrdtr=False,
                rtscts=False,
            )
            was_open = True
            print(f"[monitor] UART otvoren: {port} @ {baud}", flush=True)
            _set_status(True, port, "")
            buf = b""
            silent = 0.0
            while True:
                try:
                    while True:
                        cmd = uart_cmd_q.get_nowait()
                        ser.write(cmd.encode("ascii") if isinstance(cmd, str) else cmd)
                        ser.flush()
                except Empty:
                    pass
                except SerialException:
                    break
                try:
                    chunk = ser.read(512)
                except SerialException:
                    break
                if chunk:
                    silent = 0.0
                    buf += chunk.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        text = line.decode("utf-8", errors="replace").strip()
                        if not text:
                            continue
                        if not text.startswith("{"):
                            with state_lock:
                                state["last_raw"] = text[:240]
                                state["error"] = ""
                                state["seq"] += 1
                            _notify()
                            continue
                        try:
                            ingest(json.loads(text), text)
                        except json.JSONDecodeError:
                            with state_lock:
                                state["last_raw"] = text[:240]
                                state["seq"] += 1
                            _notify()
                    continue
                silent += 0.2
                if not ser.is_open:
                    break
                if silent > 8:
                    try:
                        _ = ser.in_waiting
                    except SerialException:
                        break
        except SerialException as exc:
            print(f"[monitor] UART {port}: {exc}", flush=True)
            _set_status(
                False,
                port,
                f"COM zauzet ili nestao ({port}). Zatvori CubeIDE Serial / drugi terminal.",
            )
        except Exception as exc:
            print(f"[monitor] UART greska: {exc}", flush=True)
            _set_status(False, port, str(exc))
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
            if was_open:
                print("[monitor] UART prekid — resetujem brojace (hard reset / COM nestao)", flush=True)
                reset_board("UART prekid")
                was_open = False
            _set_status(False, port, "UART prekinut, ponovo povezujem…")
            time.sleep(1.0)


def _no_cache(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp


@app.get("/")
def index():
    return _no_cache(make_response(send_from_directory(app.static_folder, "index.html")))


@app.get("/api/state")
def api_state():
    return _no_cache(jsonify(_snapshot()))


@app.post("/api/filter")
def api_filter():
    data = request.get_json(silent=True) or {}
    if "on" not in data:
        return jsonify({"ok": False, "error": "missing on"}), 400
    on = bool(data["on"])
    line = "FILTER ON\r\n" if on else "FILTER OFF\r\n"
    try:
        uart_cmd_q.put_nowait(line)
    except Exception:
        return jsonify({"ok": False, "error": "UART queue full"}), 503
    with state_lock:
        state["filter_on"] = on
        state["seq"] += 1
    _notify()
    return _no_cache(jsonify({"ok": True, "filter_on": on}))


def _int_arg(name: str, default: int) -> int:
    try:
        return int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default


@app.get("/api/history")
def api_history():
    return _no_cache(jsonify({
        "summary": history.summary(),
        "events": history.events(
            limit=_int_arg("limit", 80),
            offset=_int_arg("offset", 0),
            severity=request.args.get("severity", ""),
            reason=request.args.get("reason", ""),
            src_ip=request.args.get("ip", ""),
        ),
        "attackers": history.attackers(),
        "incidents": history.incidents(),
        "health": history.health(),
        "timeline": history.timeline(_int_arg("hours", 24)),
        "reasons": history.reasons(),
    }))


@app.get("/api/report")
def api_report():
    body = report.build_html()
    resp = make_response(body)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="{report.filename()}"'
    return _no_cache(resp)


@app.get("/api/report.pdf")
def api_report_pdf():
    from pdf_report import build_pdf, pdf_filename

    body = build_pdf()
    resp = make_response(body)
    resp.headers["Content-Type"] = "application/pdf"
    resp.headers["Content-Disposition"] = f'attachment; filename="{pdf_filename()}"'
    return _no_cache(resp)


@app.get("/api/history.csv")
def api_history_csv():
    body = history.export_csv(
        severity=request.args.get("severity", ""),
        reason=request.args.get("reason", ""),
        src_ip=request.args.get("ip", ""),
    )
    resp = make_response(body)
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=stm32-filter-istorija.csv"
    return _no_cache(resp)


@app.get("/sw.js")
def service_worker():
    resp = make_response(send_from_directory(app.static_folder, "sw.js"))
    resp.headers["Content-Type"] = "application/javascript"
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/stream")
def api_stream():
    def gen():
        last = -1
        while True:
            try:
                snap = push_q.get(timeout=1.0)
            except Empty:
                snap = _snapshot()
            if snap.get("seq") == last:
                yield ": keepalive\n\n"
                continue
            last = snap.get("seq")
            yield f"data: {json.dumps(snap)}\n\n"

    resp = Response(gen(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Accel-Buffering"] = "no"
    return resp


def main() -> int:
    parser = argparse.ArgumentParser(description="STM32 filter dashboard")
    parser.add_argument("port", nargs="?", help="COM port, npr. COM5 (ako izostavis, trazi ST-LINK)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port-http", type=int, default=8050, dest="http_port")
    args = parser.parse_args()

    ports = list_serial_ports()
    if ports:
        print("Pronadjeni COM portovi:", flush=True)
        for p in ports:
            print(f"  {p.device}: {p.description}", flush=True)
    else:
        print("Nema COM portova. Ukljuci ST-LINK i zatvori CubeIDE Serial.", flush=True)

    chosen = find_stlink_port(args.port)
    if not chosen:
        print("Nisam nasao ST-LINK. Pokreni ponovo ili navedi port: python control/monitor/app.py COM5", flush=True)
        return 2

    history.init()
    state["history"] = history.summary()
    state["health"] = history.health()
    state["port"] = chosen
    threading.Thread(target=serial_loop, args=(args.port, args.baud), daemon=True).start()

    print(f"Dashboard: http://{args.host}:{args.http_port}", flush=True)
    print(f"Slusam {chosen} @ {args.baud}. Zatvori CubeIDE Serial / miniterm / Tera Term.", flush=True)
    app.run(host=args.host, port=args.http_port, threaded=True, use_reloader=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
