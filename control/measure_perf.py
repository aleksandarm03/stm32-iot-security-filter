#!/usr/bin/env python3
"""Merenje latencije STM32 filtera: Protection OFF vs ON.

Oba moda idu na 192.168.60.50. Laptop ne sme na 192.168.50.10/.102 —
to nije „direktno“, nego bypass na istom proxy-ju.

    py.exe control\\measure_perf.py
    py.exe control\\measure_perf.py --n 40 --gap 2.0

Dashboard (http://127.0.0.1:8050) ako radi sam prebacuje FILTER OFF/ON.
Ako ne radi, skripta pauzira da ti kliknes dugme.

CSV + opciono PNG (ako je matplotlib instaliran).
"""

from __future__ import annotations

import os

import argparse
import csv
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

FILTER_HOST = "192.168.60.50"
LOCK_TOKEN = os.environ["LOCK_TOKEN"]
DASHBOARD = "http://127.0.0.1:8050"
TIMEOUT = 8.0


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    frac = k - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def summarize(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "min_ms": round(min(values), 2),
        "max_ms": round(max(values), 2),
        "mean_ms": round(statistics.mean(values), 2),
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(percentile(values, 95), 2),
        "stdev_ms": round(statistics.pstdev(values), 2) if len(values) > 1 else 0.0,
    }


def dashboard_set(on: bool) -> bool:
    try:
        r = requests.post(
            f"{DASHBOARD}/api/filter",
            json={"on": on},
            timeout=2,
        )
        return r.ok
    except requests.RequestException:
        return False


def dashboard_filter_on() -> bool | None:
    try:
        r = requests.get(f"{DASHBOARD}/api/state", timeout=2)
        if not r.ok:
            return None
        return bool(r.json().get("filter_on", True))
    except requests.RequestException:
        return None


def ensure_mode(want_on: bool) -> None:
    label = "Protection ON" if want_on else "Protection OFF"
    if dashboard_set(want_on):
        time.sleep(1.2)
        got = dashboard_filter_on()
        if got is want_on:
            print(f"  Dashboard: {label}")
            return
        print(f"  Dashboard odgovorio, ali filter_on={got}. Proveri UART.")
    print(f"  Dashboard nije dostupan. Na tabli stavi {label}, pa Enter.")
    input("  Enter kad je rezim spreman... ")


def one_status() -> tuple[int | None, float, str]:
    headers = {"Connection": "close"}
    url = f"http://{FILTER_HOST}/status"
    t0 = time.perf_counter()
    try:
        r = requests.get(url, headers=headers, timeout=TIMEOUT)
        ms = (time.perf_counter() - t0) * 1000.0
        return r.status_code, ms, ""
    except requests.RequestException as exc:
        ms = (time.perf_counter() - t0) * 1000.0
        return None, ms, str(exc)


def run_batch(mode: str, n: int, gap: float, warmup: int) -> list[dict]:
    rows: list[dict] = []
    print(f"\n--- {mode}: warmup {warmup} + merenje {n} ---")
    for i in range(warmup):
        code, ms, err = one_status()
        print(f"  warmup {i + 1}/{warmup}  {code}  {ms:.1f} ms  {err}")
        time.sleep(gap)
    for i in range(1, n + 1):
        code, ms, err = one_status()
        ok = code == 200 and not err
        rows.append(
            {
                "utc": utc_now(),
                "mode": mode,
                "seq": i,
                "op": "GET /status",
                "http": code if code is not None else "",
                "ok": ok,
                "latency_ms": round(ms, 3),
                "error": err,
            }
        )
        mark = "OK" if ok else "FAIL"
        print(f"  {i:03d}/{n}  {mark}  {code}  {ms:.1f} ms")
        if i < n:
            time.sleep(gap)
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = ["utc", "mode", "seq", "op", "http", "ok", "latency_ms", "error"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def try_plots(out_dir: Path, off_ms: list[float], on_ms: list[float]) -> list[Path]:
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("  matplotlib nije instaliran — samo CSV. Za grafike:")
        print("    py.exe -m pip install matplotlib")
        return []

    made: list[Path] = []
    labels = ["Protection OFF", "Protection ON"]
    data = [off_ms, on_ms]

    def _boxplot(ax, *, showfliers: bool) -> None:
        try:
            ax.boxplot(data, tick_labels=labels, showmeans=True, showfliers=showfliers)
        except TypeError:
            ax.boxplot(data, labels=labels, showmeans=True, showfliers=showfliers)
        ax.set_ylabel("Latencija (ms)")
        ax.grid(axis="y", linestyle=":", alpha=0.5)

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    _boxplot(ax, showfliers=True)
    ax.set_title("GET /status kroz STM32 — OFF vs ON (svi HTTP 200)")
    fig.tight_layout()
    p = out_dir / "latency_box.png"
    fig.savefig(p, dpi=140)
    plt.close(fig)
    made.append(p)

    # Ista raspodela bez outlier-a, da se kutije vide u radu.
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    _boxplot(ax, showfliers=False)
    typical = [v for v in off_ms + on_ms if v <= 150]
    if typical:
        ax.set_ylim(0, max(80.0, max(typical) * 1.15))
    ax.set_title("GET /status — tipicni opseg (outlieri sakriveni)")
    fig.tight_layout()
    p = out_dir / "latency_box_typ.png"
    fig.savefig(p, dpi=160)
    plt.close(fig)
    made.append(p)

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    if off_ms:
        ax.plot(range(1, len(off_ms) + 1), off_ms, marker="o", ms=3, label="OFF")
    if on_ms:
        ax.plot(range(1, len(on_ms) + 1), on_ms, marker="o", ms=3, label="ON")
    ax.set_xlabel("Redni broj zahteva")
    ax.set_ylabel("Latencija (ms)")
    ax.set_title("GET /status — tok merenja")
    ax.legend()
    ax.grid(linestyle=":", alpha=0.5)
    fig.tight_layout()
    p = out_dir / "latency_line.png"
    fig.savefig(p, dpi=140)
    plt.close(fig)
    made.append(p)

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    medians = [
        statistics.median(off_ms) if off_ms else 0,
        statistics.median(on_ms) if on_ms else 0,
    ]
    p95s = [percentile(off_ms, 95), percentile(on_ms, 95)]
    x = range(len(labels))
    w = 0.35
    ax.bar([i - w / 2 for i in x], medians, w, label="medijana")
    ax.bar([i + w / 2 for i in x], p95s, w, label="P95")
    ax.set_xticks(list(x), labels)
    ax.set_ylabel("ms")
    ax.set_title("Medijana i P95 (HTTP 200)")
    ax.legend()
    ax.grid(axis="y", linestyle=":", alpha=0.4)
    fig.tight_layout()
    p = out_dir / "latency_bars.png"
    fig.savefig(p, dpi=140)
    plt.close(fig)
    made.append(p)
    return made


def main() -> int:
    parser = argparse.ArgumentParser(description="OFF vs ON latencija kroz STM32")
    parser.add_argument("--n", type=int, default=40, help="broj merenja po rezimu")
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--gap", type=float, default=2.0, help="s izmedju zahteva (W5500 listen)")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="folder za CSV/PNG (podrazumevano control/perf_out)",
    )
    args = parser.parse_args()

    out_dir = args.out or (Path(__file__).resolve().parent / "perf_out")
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Cilj: http://192.168.60.50/status")
    print("Laptop mora biti 192.168.61.2. Dashboard pozeljan na :8050.")
    probe = one_status()
    if probe[0] is None:
        print(f"FAIL: filter ne odgovara ({probe[2]})")
        print("Ping 192.168.60.50 i ostavi STM ukljucen.")
        return 1
    print(f"Probe: HTTP {probe[0]}  {probe[1]:.1f} ms")

    ensure_mode(False)
    off_rows = run_batch("off", args.n, args.gap, args.warmup)
    ensure_mode(True)
    on_rows = run_batch("on", args.n, args.gap, args.warmup)

    rows = off_rows + on_rows
    csv_path = out_dir / "latency.csv"
    write_csv(csv_path, rows)

    def good_ms(batch: list[dict]) -> list[float]:
        return [float(r["latency_ms"]) for r in batch if r["ok"]]

    off_ms = good_ms(off_rows)
    on_ms = good_ms(on_rows)
    summary = {
        "host": FILTER_HOST,
        "op": "GET /status",
        "n_requested": args.n,
        "gap_s": args.gap,
        "off": summarize(off_ms),
        "on": summarize(on_ms),
        "off_fail": len(off_rows) - len(off_ms),
        "on_fail": len(on_rows) - len(on_ms),
        "delta_mean_ms": None,
        "delta_median_ms": None,
    }
    if off_ms and on_ms:
        summary["delta_mean_ms"] = round(
            summary["on"]["mean_ms"] - summary["off"]["mean_ms"], 2
        )
        summary["delta_median_ms"] = round(
            summary["on"]["median_ms"] - summary["off"]["median_ms"], 2
        )

    json_path = out_dir / "summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== REZIME (samo HTTP 200) ===")
    print(f"OFF  n={summary['off'].get('n', 0)}/{args.n}  fail={summary['off_fail']}  "
          f"mean={summary['off'].get('mean_ms')}  "
          f"median={summary['off'].get('median_ms')}  p95={summary['off'].get('p95_ms')} ms")
    print(f"ON   n={summary['on'].get('n', 0)}/{args.n}  fail={summary['on_fail']}  "
          f"mean={summary['on'].get('mean_ms')}  "
          f"median={summary['on'].get('median_ms')}  p95={summary['on'].get('p95_ms')} ms")
    if summary["delta_median_ms"] is not None:
        s1 = "+" if summary["delta_median_ms"] >= 0 else ""
        print(f"ON - OFF (medijana): {s1}{summary['delta_median_ms']} ms")
    if summary["delta_mean_ms"] is not None:
        s2 = "+" if summary["delta_mean_ms"] >= 0 else ""
        print(f"ON - OFF (srednja):  {s2}{summary['delta_mean_ms']} ms")

    plots = try_plots(out_dir, off_ms, on_ms)
    print(f"\nCSV: {csv_path}")
    print(f"JSON: {json_path}")
    for p in plots:
        print(f"PNG: {p}")
    print("Excel: Data → From Text/CSV → latency.csv, pa Insert → Chart.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
