"""Samostalni HTML izveštaj o napadima — otvara se, štampa i čuva kao PDF."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape

import history

REASON_SR = {
    "ok": "allowed",
    "bypass": "bypass",
    "replay": "replay",
    "unauthorized_ip": "unauthorized IP",
    "parse_error": "malformed request",
    "no_nonce": "missing nonce",
    "connect_fail": "target unreachable",
    "no_wssecurity": "no WS-Security",
    "incomplete_soap": "truncated SOAP",
    "nepoznato": "unknown",
}

SEV_SR = {"block": "blocked", "allow": "allowed", "info": "info"}


def _h(value) -> str:
    return escape("" if value is None else str(value), quote=True)


def _reason(code: str | None) -> str:
    if not code:
        return "—"
    return REASON_SR.get(code, code)


def build_html() -> str:
    summary = history.summary()
    attackers = history.attackers(limit=80)
    incidents = history.incidents(limit=40)
    health = history.health()
    reasons = history.reasons()
    timeline = history.timeline(24)
    blocks = history.events(limit=200, severity="block")
    recent = history.events(limit=120)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    max_reason = max((int(r.get("n") or 0) for r in reasons), default=1) or 1
    reason_rows = "".join(
        f"""<tr>
          <td>{_h(_reason(r.get("reason")))}</td>
          <td class="num">{_h(r.get("n"))}</td>
          <td><div class="bar"><i style="width:{min(100, int(r.get("n") or 0) * 100 / max_reason)}%"></i></div></td>
        </tr>"""
        for r in reasons
    ) or '<tr><td colspan="3" class="empty">No blocks in history.</td></tr>'

    attacker_rows = "".join(
        f"""<tr>
          <td class="mono">{_h(a.get("src_ip"))}</td>
          <td class="num">{_h(a.get("blocked"))}</td>
          <td class="num">{_h(a.get("replay"))}</td>
          <td class="num">{_h(a.get("unauth"))}</td>
          <td>{_h((a.get("last_seen") or "")[:19])}</td>
          <td>{_h(_reason(a.get("last_reason")))}</td>
        </tr>"""
        for a in attackers
    ) or '<tr><td colspan="6" class="empty">No source IPs stored.</td></tr>'

    incident_rows = "".join(
        f"""<tr>
          <td class="mono">{_h(i.get("src_ip") or "—")}</td>
          <td>{_h(_reason(i.get("reason")))}</td>
          <td>{_h(i.get("dev") or "—")}</td>
          <td class="num">{_h(i.get("hits"))}</td>
          <td>{_h((i.get("first_seen") or "")[:19])}</td>
          <td>{_h((i.get("last_seen") or "")[:19])}</td>
        </tr>"""
        for i in incidents
    ) or '<tr><td colspan="6" class="empty">No incidents.</td></tr>'

    def _health_line(dev: str, title: str) -> str:
        h = health.get(dev) or {}
        return (
            f"<tr><td>{_h(title)}</td>"
            f"<td>{_h(h.get('last_ok') or 'nema')}</td>"
            f"<td>{_h(h.get('last_fail') or 'nema')}</td>"
            f"<td class='num'>{_h(h.get('fail_n') or 0)}</td></tr>"
        )

    health_rows = _health_line("lock", "Smart lock") + _health_line("camera", "Camera")

    block_rows = "".join(
        f"""<tr>
          <td>{_h(e.get("recv_iso"))}</td>
          <td class="mono">{_h(e.get("src_ip") or "—")}</td>
          <td>{_h(e.get("dev") or "—")}</td>
          <td>{_h(_reason(e.get("reason")))}</td>
          <td>{_h(e.get("op") or e.get("info") or "—")}</td>
        </tr>"""
        for e in blocks
    ) or '<tr><td colspan="5" class="empty">No blocked attacks yet.</td></tr>'

    event_rows = "".join(
        f"""<tr class="{_h(e.get("severity"))}">
          <td>{_h(e.get("recv_iso"))}</td>
          <td class="mono">{_h(e.get("src_ip") or "—")}</td>
          <td>{_h(e.get("dev") or "—")}</td>
          <td>{_h(_reason(e.get("reason")))}</td>
          <td>{_h(SEV_SR.get(e.get("severity") or "", e.get("severity")))}</td>
          <td>{_h(e.get("op") or e.get("info") or "—")}</td>
        </tr>"""
        for e in recent
    ) or '<tr><td colspan="6" class="empty">History is empty.</td></tr>'

    tl_max = max((int(p.get("blocked") or 0) + int(p.get("allowed") or 0) for p in timeline), default=1) or 1
    tl_bars = "".join(
        f"""<div class="tl">
          <span>{_h((p.get("bucket") or "")[11:])}</span>
          <div class="tl-track">
            <i class="ok" style="width:{min(100, int(p.get("allowed") or 0) * 100 / tl_max)}%"></i>
            <i class="bad" style="width:{min(100, int(p.get("blocked") or 0) * 100 / tl_max)}%"></i>
          </div>
          <em>{_h(p.get("blocked"))}/{_h(p.get("allowed"))}</em>
        </div>"""
        for p in timeline[-48:]
    ) or '<p class="empty">No activity in the last 24 hours.</p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>IoT-LAB — attack report</title>
  <style>
    :root {{
      --ink: #122033; --muted: #5b6b82; --line: #d7deea;
      --ok: #1a7f4b; --bad: #b42318; --accent: #0f6c7a; --bg: #f4f7fb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; color: var(--ink); background: var(--bg);
      font: 14px/1.5 "Segoe UI", system-ui, sans-serif;
    }}
    .page {{ max-width: 920px; margin: 0 auto; padding: 28px 28px 48px; }}
    header {{
      display: flex; justify-content: space-between; gap: 16px;
      border-bottom: 3px solid var(--accent); padding-bottom: 16px; margin-bottom: 22px;
    }}
    .brand {{ letter-spacing: .16em; text-transform: uppercase; color: var(--accent);
      font-size: 11px; font-weight: 700; margin: 0; }}
    h1 {{ margin: 4px 0 0; font-size: 26px; }}
    .meta {{ text-align: right; color: var(--muted); font-size: 12px; }}
    .hint {{
      background: #e7f4f6; border: 1px solid #b9dde3; color: #0f4c56;
      padding: 10px 12px; border-radius: 8px; margin: 0 0 20px; font-size: 13px;
    }}
    .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 22px; }}
    .kpi {{ background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }}
    .kpi span {{ display: block; color: var(--muted); font-size: 12px; }}
    .kpi strong {{ display: block; font-size: 26px; margin-top: 4px; }}
    .kpi.bad strong {{ color: var(--bad); }}
    .kpi.ok strong {{ color: var(--ok); }}
    h2 {{ font-size: 16px; margin: 26px 0 10px; color: var(--accent); }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; }}
    th, td {{ border-bottom: 1px solid var(--line); text-align: left; padding: 7px 8px; font-size: 12.5px; }}
    th {{ color: var(--muted); font-weight: 600; background: #eef3f8; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .mono {{ font-family: Consolas, "Courier New", monospace; }}
    tr.block td {{ color: var(--bad); }}
    tr.allow td {{ color: var(--ok); }}
    .empty {{ color: var(--muted); font-style: italic; }}
    .bar {{ height: 8px; background: #e8eef5; border-radius: 99px; overflow: hidden; }}
    .bar i {{ display: block; height: 100%; background: var(--bad); }}
    .tl {{ display: grid; grid-template-columns: 48px 1fr 52px; gap: 8px; align-items: center; margin: 4px 0; font-size: 11px; color: var(--muted); }}
    .tl-track {{ display: flex; height: 8px; background: #e8eef5; border-radius: 99px; overflow: hidden; }}
    .tl-track i {{ display: block; height: 100%; }}
    .tl-track .ok {{ background: #3dd68c; }}
    .tl-track .bad {{ background: #ff6b6b; }}
    footer {{ margin-top: 28px; color: var(--muted); font-size: 11px; border-top: 1px solid var(--line); padding-top: 10px; }}
    @media print {{
      body {{ background: #fff; }}
      .page {{ padding: 0; max-width: none; }}
      .hint {{ display: none; }}
      .kpi, table {{ break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <header>
      <div>
        <p class="brand">IoT-LAB · STM32 network filter</p>
        <h1>Attack report</h1>
      </div>
      <div class="meta">
        Generated: {_h(generated)}<br>
        Last block: {_h(summary.get("last_block_iso") or "none")}
      </div>
    </header>
    <p class="hint">HTML copy of the report. Use Download PDF on the dashboard for a printable document.</p>
    <section class="kpis">
      <article class="kpi"><span>Total events</span><strong>{_h(summary.get("total"))}</strong></article>
      <article class="kpi bad"><span>Blocked</span><strong>{_h(summary.get("blocked"))}</strong></article>
      <article class="kpi ok"><span>Allowed</span><strong>{_h(summary.get("allowed"))}</strong></article>
      <article class="kpi bad"><span>Unique attackers</span><strong>{_h(summary.get("attackers"))}</strong></article>
    </section>
    <h2>Device health</h2>
    <table>
      <thead><tr><th>Target</th><th>Last successful forward</th><th>Last connect_fail</th><th class="num">Fails</th></tr></thead>
      <tbody>{health_rows}</tbody>
    </table>
    <h2>Incidents (IP + reason)</h2>
    <table>
      <thead><tr><th>IP</th><th>Reason</th><th>Device</th><th class="num">Count</th><th>First</th><th>Last</th></tr></thead>
      <tbody>{incident_rows}</tbody>
    </table>
    <h2>Activity — last 24 hours</h2>
    <p class="empty">Green = allowed, red = blocked.</p>
    {tl_bars}
    <h2>Block reasons</h2>
    <table>
      <thead><tr><th>Reason</th><th class="num">Count</th><th>Share</th></tr></thead>
      <tbody>{reason_rows}</tbody>
    </table>
    <h2>Sources by IP</h2>
    <table>
      <thead>
        <tr><th>IP</th><th class="num">Blocked</th><th class="num">Replay</th>
            <th class="num">Unauthorized</th><th>Last seen</th><th>Last reason</th></tr>
      </thead>
      <tbody>{attacker_rows}</tbody>
    </table>
    <h2>Blocked attacks</h2>
    <table>
      <thead><tr><th>Time (UTC)</th><th>IP</th><th>Device</th><th>Reason</th><th>Operation</th></tr></thead>
      <tbody>{block_rows}</tbody>
    </table>
    <h2>Recent events</h2>
    <table>
      <thead><tr><th>Time (UTC)</th><th>IP</th><th>Device</th><th>Reason</th><th>Status</th><th>Operation</th></tr></thead>
      <tbody>{event_rows}</tbody>
    </table>
    <footer>IoT-LAB · STM32 USART event log · not a raw CSV export.</footer>
  </div>
</body>
</html>
"""


def filename() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return f"stm32-filter-izvestaj-{stamp}.html"
