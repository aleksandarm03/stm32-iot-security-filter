"""Trajni dnevnik događaja STM32 filtera (SQLite)."""

from __future__ import annotations

import csv
import io
import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "data" / "history.db"

BLOCK_REASONS = frozenset({
    "replay",
    "unauthorized_ip",
    "parse_error",
    "no_nonce",
    "connect_fail",
    "no_wssecurity",
    "incomplete_soap",
})

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def classify(ev: dict) -> str | None:
    et = ev.get("type")
    if et == "stats":
        return None
    reason = ev.get("reason")
    if et == "info" or ev.get("dev") == "system":
        return "info"
    if et == "block" or reason in BLOCK_REASONS or ev.get("fwd") is False:
        if reason == "ok" and ev.get("fwd") is True:
            return "allow"
        return "block"
    if ev.get("fwd") is True or reason == "ok":
        return "allow"
    return "info"


def _connect() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA synchronous=NORMAL")
        _conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recv_iso TEXT NOT NULL,
                board_ts INTEGER,
                type TEXT,
                severity TEXT NOT NULL,
                dev TEXT,
                reason TEXT,
                src_ip TEXT,
                op TEXT,
                fingerprint TEXT,
                forwarded INTEGER,
                info TEXT,
                raw TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_events_recv ON events(recv_iso);
            CREATE INDEX IF NOT EXISTS idx_events_ip ON events(src_ip);
            CREATE INDEX IF NOT EXISTS idx_events_sev ON events(severity);
            CREATE INDEX IF NOT EXISTS idx_events_reason ON events(reason);
            """
        )
        _conn.commit()
    return _conn


def init() -> None:
    with _lock:
        _connect()


def persist(ev: dict, raw: str = "") -> dict | None:
    severity = classify(ev)
    if not severity:
        return None
    src = (ev.get("src") or "").strip() or None
    recv = str(ev.get("_recv") or "").replace("T", " ").replace("Z", "")[:19]
    board_ts = ev.get("ts")
    try:
        board_ts = int(board_ts) if board_ts is not None else None
    except (TypeError, ValueError):
        board_ts = None
    fwd = ev.get("fwd")
    forwarded = None if fwd is None else (1 if fwd else 0)
    with _lock:
        con = _connect()
        cur = con.execute(
            """
            INSERT INTO events (
                recv_iso, board_ts, type, severity, dev, reason, src_ip,
                op, fingerprint, forwarded, info, raw
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                recv,
                board_ts,
                ev.get("type"),
                severity,
                ev.get("dev"),
                ev.get("reason"),
                src,
                ev.get("op"),
                ev.get("fp"),
                forwarded,
                ev.get("info"),
                (raw or "")[:500],
            ),
        )
        con.commit()
        row_id = cur.lastrowid
    if severity != "block":
        return None
    return {
        "id": row_id,
        "severity": severity,
        "src": src or "",
        "reason": ev.get("reason") or "block",
        "dev": ev.get("dev") or "",
        "op": ev.get("op") or ev.get("info") or "",
        "recv": recv,
    }


def _where(severity: str, reason: str, src_ip: str) -> tuple[str, list]:
    clauses = ["1=1"]
    args: list = []
    if severity in ("block", "allow", "info"):
        clauses.append("severity = ?")
        args.append(severity)
    if reason:
        clauses.append("reason = ?")
        args.append(reason)
    if src_ip:
        clauses.append("src_ip LIKE ?")
        args.append(f"%{src_ip}%")
    return " AND ".join(clauses), args


def events(limit: int = 100, offset: int = 0, severity: str = "",
           reason: str = "", src_ip: str = "") -> list[dict]:
    where, args = _where(severity, reason, src_ip)
    args.extend([max(1, min(limit, 500)), max(0, offset)])
    with _lock:
        rows = _connect().execute(
            f"""
            SELECT id, recv_iso, board_ts, type, severity, dev, reason,
                   src_ip, op, fingerprint, forwarded, info
            FROM events
            WHERE {where}
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            args,
        ).fetchall()
    return [dict(r) for r in rows]


def attackers(limit: int = 50) -> list[dict]:
    with _lock:
        rows = _connect().execute(
            """
            SELECT
                src_ip,
                COUNT(*) AS hits,
                SUM(CASE WHEN severity = 'block' THEN 1 ELSE 0 END) AS blocked,
                SUM(CASE WHEN reason = 'replay' THEN 1 ELSE 0 END) AS replay,
                SUM(CASE WHEN reason = 'unauthorized_ip' THEN 1 ELSE 0 END) AS unauth,
                MAX(recv_iso) AS last_seen,
                (SELECT reason FROM events e2
                 WHERE e2.src_ip = events.src_ip
                 ORDER BY e2.id DESC LIMIT 1) AS last_reason
            FROM events
            WHERE src_ip IS NOT NULL AND src_ip != ''
            GROUP BY src_ip
            ORDER BY blocked DESC, hits DESC, last_seen DESC
            LIMIT ?
            """,
            (max(1, min(limit, 200)),),
        ).fetchall()
    return [dict(r) for r in rows]


def timeline(hours: int = 24) -> list[dict]:
    hours = max(1, min(hours, 168))
    with _lock:
        rows = _connect().execute(
            """
            SELECT
                substr(recv_iso, 1, 16) AS bucket,
                SUM(CASE WHEN severity = 'block' THEN 1 ELSE 0 END) AS blocked,
                SUM(CASE WHEN severity = 'allow' THEN 1 ELSE 0 END) AS allowed
            FROM events
            WHERE recv_iso >= datetime('now', 'utc', ?)
            GROUP BY bucket
            ORDER BY bucket ASC
            """,
            (f"-{hours} hours",),
        ).fetchall()
    return [dict(r) for r in rows]


def reasons() -> list[dict]:
    with _lock:
        rows = _connect().execute(
            """
            SELECT COALESCE(reason, 'nepoznato') AS reason, COUNT(*) AS n
            FROM events
            WHERE severity = 'block'
            GROUP BY reason
            ORDER BY n DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def summary() -> dict:
    with _lock:
        con = _connect()
        total, blocked, allowed = con.execute(
            """
            SELECT
                COUNT(*),
                SUM(CASE WHEN severity = 'block' THEN 1 ELSE 0 END),
                SUM(CASE WHEN severity = 'allow' THEN 1 ELSE 0 END)
            FROM events
            """
        ).fetchone()
        attackers_n = con.execute(
            """
            SELECT COUNT(DISTINCT src_ip)
            FROM events
            WHERE severity = 'block' AND src_ip IS NOT NULL AND src_ip != ''
            """
        ).fetchone()[0]
        last = con.execute(
            """
            SELECT recv_iso FROM events
            WHERE severity = 'block'
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
    return {
        "total": int(total or 0),
        "blocked": int(blocked or 0),
        "allowed": int(allowed or 0),
        "attackers": int(attackers_n or 0),
        "last_block_iso": last[0] if last else None,
    }


def incidents(limit: int = 40) -> list[dict]:
    with _lock:
        rows = _connect().execute(
            """
            SELECT
                COALESCE(src_ip, '') AS src_ip,
                COALESCE(reason, 'nepoznato') AS reason,
                COALESCE(dev, '') AS dev,
                COUNT(*) AS hits,
                MIN(recv_iso) AS first_seen,
                MAX(recv_iso) AS last_seen,
                (SELECT op FROM events e2
                 WHERE e2.src_ip = events.src_ip
                   AND COALESCE(e2.reason, '') = COALESCE(events.reason, '')
                   AND e2.severity = 'block'
                 ORDER BY e2.id DESC LIMIT 1) AS last_op
            FROM events
            WHERE severity = 'block'
            GROUP BY src_ip, reason, dev
            ORDER BY last_seen DESC, hits DESC
            LIMIT ?
            """,
            (max(1, min(limit, 200)),),
        ).fetchall()
    return [dict(r) for r in rows]


def health() -> dict:
    out = {
        "lock": {"last_ok": None, "last_fail": None, "ok_n": 0, "fail_n": 0},
        "camera": {"last_ok": None, "last_fail": None, "ok_n": 0, "fail_n": 0},
    }
    with _lock:
        con = _connect()
        for dev in ("lock", "camera"):
            ok = con.execute(
                """
                SELECT MAX(recv_iso), COUNT(*)
                FROM events
                WHERE dev = ? AND (severity = 'allow' OR forwarded = 1)
                """,
                (dev,),
            ).fetchone()
            fail = con.execute(
                """
                SELECT MAX(recv_iso), COUNT(*)
                FROM events
                WHERE dev = ? AND reason = 'connect_fail'
                """,
                (dev,),
            ).fetchone()
            out[dev]["last_ok"] = ok[0]
            out[dev]["ok_n"] = int(ok[1] or 0)
            out[dev]["last_fail"] = fail[0]
            out[dev]["fail_n"] = int(fail[1] or 0)
    return out


def export_csv(severity: str = "", reason: str = "", src_ip: str = "") -> str:
    rows = events(limit=500, severity=severity, reason=reason, src_ip=src_ip)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "time_utc", "ip", "device", "reason", "status", "operation", "info", "board_ts"])
    for r in rows:
        w.writerow([
            r.get("id"),
            r.get("recv_iso"),
            r.get("src_ip") or "",
            r.get("dev") or "",
            r.get("reason") or "",
            r.get("severity") or "",
            r.get("op") or "",
            r.get("info") or "",
            r.get("board_ts") if r.get("board_ts") is not None else "",
        ])
    return buf.getvalue()
