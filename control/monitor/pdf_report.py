"""PDF izveštaj o napadima (fpdf2 + Windows Unicode font)."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fpdf import FPDF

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

DEV_SR = {"lock": "Smart lock", "camera": "Camera", "system": "System"}

FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\arial.ttf"),
    Path(r"C:\Windows\Fonts\calibri.ttf"),
    Path(r"C:\Windows\Fonts\segoeui.ttf"),
]


def _font() -> Path:
    for p in FONT_CANDIDATES:
        if p.is_file():
            return p
    raise FileNotFoundError("Nema Arial/Calibri/Segoe UI u C:\\Windows\\Fonts")


def _r(code: str | None) -> str:
    return REASON_SR.get(code or "", code or "—")


def _d(dev: str | None) -> str:
    return DEV_SR.get(dev or "", dev or "—")


class AttackReport(FPDF):
    def header(self) -> None:
        self.set_font("Ui", "B", 11)
        self.set_text_color(15, 108, 122)
        self.cell(0, 8, "IoT-LAB  ·  STM32 network filter", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Ui", "B", 18)
        self.set_text_color(18, 32, 51)
        self.cell(0, 10, "Attack report", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(15, 108, 122)
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.ln(6)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Ui", "", 8)
        self.set_text_color(91, 107, 130)
        self.cell(0, 8, f"Page {self.page_no()}  ·  STM32 USART event log", align="C")


def build_pdf() -> bytes:
    summary = history.summary()
    incidents = history.incidents(limit=40)
    health = history.health()
    reasons = history.reasons()
    blocks = history.events(limit=80, severity="block")
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    pdf = AttackReport(format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_font("Ui", "", str(_font()))
    pdf.add_font("Ui", "B", str(_font()))
    pdf.add_page()

    pdf.set_font("Ui", "", 10)
    pdf.set_text_color(91, 107, 130)
    pdf.cell(0, 6, f"Generated: {generated}   ·   last block: {summary.get('last_block_iso') or 'none'}",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    def kpi(label: str, value) -> None:
        x = pdf.get_x()
        y = pdf.get_y()
        pdf.set_fill_color(238, 243, 248)
        pdf.rect(x, y, 45, 16, style="F")
        pdf.set_xy(x + 2, y + 2)
        pdf.set_font("Ui", "", 8)
        pdf.set_text_color(91, 107, 130)
        pdf.cell(41, 5, label)
        pdf.set_xy(x + 2, y + 7)
        pdf.set_font("Ui", "B", 14)
        pdf.set_text_color(18, 32, 51)
        pdf.cell(41, 7, str(value or 0))
        pdf.set_xy(x + 47, y)

    kpi("Total", summary.get("total"))
    kpi("Blocked", summary.get("blocked"))
    kpi("Allowed", summary.get("allowed"))
    kpi("Attackers", summary.get("attackers"))
    pdf.ln(20)

    pdf.set_font("Ui", "B", 12)
    pdf.set_text_color(15, 108, 122)
    pdf.cell(0, 8, "Device health", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Ui", "", 10)
    pdf.set_text_color(18, 32, 51)
    for key, title in (("lock", "Smart lock"), ("camera", "Camera")):
        h = health.get(key) or {}
        pdf.cell(
            0,
            6,
            f"{title}: last forward {h.get('last_ok') or 'none'}  ·  "
            f"connect_fail {h.get('fail_n') or 0}x  (last {h.get('last_fail') or 'none'})",
            new_x="LMARGIN",
            new_y="NEXT",
        )
    pdf.ln(3)

    pdf.set_font("Ui", "B", 12)
    pdf.set_text_color(15, 108, 122)
    pdf.cell(0, 8, "Incidents (IP + reason)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Ui", "B", 8)
    pdf.set_fill_color(238, 243, 248)
    pdf.set_text_color(91, 107, 130)
    cols = (("IP", 38), ("Reason", 36), ("Device", 26), ("#", 12), ("First", 36), ("Last", 36))
    for name, w in cols:
        pdf.cell(w, 6, name, fill=True)
    pdf.ln()
    pdf.set_font("Ui", "", 8)
    pdf.set_text_color(18, 32, 51)
    if not incidents:
        pdf.cell(0, 6, "No blocks in history.")
        pdf.ln()
    for inc in incidents:
        pdf.cell(38, 6, str(inc.get("src_ip") or "—"))
        pdf.cell(36, 6, _r(inc.get("reason")))
        pdf.cell(26, 6, _d(inc.get("dev")))
        pdf.cell(12, 6, str(inc.get("hits") or 0))
        pdf.cell(36, 6, str(inc.get("first_seen") or "")[:19])
        pdf.cell(36, 6, str(inc.get("last_seen") or "")[:19])
        pdf.ln()

    pdf.ln(3)
    pdf.set_font("Ui", "B", 12)
    pdf.set_text_color(15, 108, 122)
    pdf.cell(0, 8, "Block reasons", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Ui", "", 10)
    pdf.set_text_color(18, 32, 51)
    if not reasons:
        pdf.cell(0, 6, "No blocks.", new_x="LMARGIN", new_y="NEXT")
    for r in reasons:
        pdf.cell(0, 6, f"{_r(r.get('reason'))}: {r.get('n')}", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    pdf.set_font("Ui", "B", 12)
    pdf.set_text_color(15, 108, 122)
    pdf.cell(0, 8, "Blocked attacks", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Ui", "B", 8)
    pdf.set_fill_color(238, 243, 248)
    pdf.set_text_color(91, 107, 130)
    for name, w in (("Time UTC", 38), ("IP", 36), ("Device", 26), ("Reason", 32), ("Operation", 50)):
        pdf.cell(w, 6, name, fill=True)
    pdf.ln()
    pdf.set_font("Ui", "", 8)
    pdf.set_text_color(18, 32, 51)
    if not blocks:
        pdf.cell(0, 6, "No blocked attacks yet.")
        pdf.ln()
    for e in blocks:
        pdf.cell(38, 6, str(e.get("recv_iso") or "")[:19])
        pdf.cell(36, 6, str(e.get("src_ip") or "—"))
        pdf.cell(26, 6, _d(e.get("dev")))
        pdf.cell(32, 6, _r(e.get("reason")))
        op = str(e.get("op") or e.get("info") or "—")
        pdf.cell(50, 6, op[:32])
        pdf.ln()

    buf = BytesIO()
    pdf.output(buf)
    return buf.getvalue()


def pdf_filename() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return f"stm32-filter-izvestaj-{stamp}.pdf"
