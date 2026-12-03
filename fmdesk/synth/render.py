"""Render synthetic documents to PDF (reportlab). Output is byte-deterministic and every
page carries a SYNTHETIC SAMPLE footer so it can never be mistaken for a real document."""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from fmdesk.models import BankStatement, EmployerLetter, Payslip
from fmdesk.synth.generator import Bundle

FOOTER = "SYNTHETIC SAMPLE - FICTIONAL DATA - NOT A REAL DOCUMENT"
W, H = A4


def _canvas(path: Path, title: str) -> Canvas:
    c = Canvas(str(path), pagesize=A4, invariant=1, pageCompression=0)
    c.setTitle(title)
    c.setAuthor("FM Evidence Desk synthetic generator")
    return c


def _footer(c: Canvas) -> None:
    c.setFont("Helvetica", 7)
    c.drawString(40, 24, FOOTER)


def _lines(c: Canvas, x: float, y: float, rows: list[str], step: float = 16) -> float:
    for r in rows:
        c.drawString(x, y, r)
        y -= step
    return y


def render_payslip(p: Payslip, path: Path) -> None:
    c = _canvas(path, f"Payslip {p.doc_id}")
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, H - 60, "PAYSLIP")
    c.setFont("Helvetica", 10)
    _lines(c, 40, H - 90, [
        f"Employer: {p.employer_name or '(not shown)'}",
        f"Employee: {p.employee_name}",
        f"Pay period: {p.pay_period_start:%d/%m/%Y} to {p.pay_period_end:%d/%m/%Y}",
        f"Pay date: {p.pay_date:%d/%m/%Y}",
        f"Gross pay: {p.gross_pay}",
        f"Total deductions: {p.deductions}",
        f"Net pay: {p.net_pay}",
    ])
    _footer(c)
    c.save()


def render_statement(s: BankStatement, path: Path) -> None:
    c = _canvas(path, f"Statement {s.doc_id}")
    pages = max(t.page for t in s.transactions) if s.transactions else 1
    for page in range(1, pages + 1):
        c.setFont("Helvetica-Bold", 14)
        c.drawString(40, H - 50, f"{s.institution} - ACCOUNT STATEMENT")
        c.setFont("Helvetica", 9)
        y = _lines(c, 40, H - 72, [
            f"Account holder(s): {', '.join(s.account_holders)}",
            f"Sort code {s.sort_code}   Account {s.account_number}",
            f"Statement period: {s.period_start:%d/%m/%Y} to {s.period_end:%d/%m/%Y}   Page {page}",
        ], 13)
        y -= 8
        c.drawString(40, y, "Line  Date         Description                                   Amount      Balance")
        y -= 14
        for t in s.transactions:
            if t.page != page:
                continue
            c.drawString(40, y, f"{t.line:<5} {t.date:%d/%m/%Y}   {t.description[:42]:<42} {t.amount:>9}  {t.balance:>10}")
            y -= 13
        _footer(c)
        c.showPage()
    c.save()


def render_letter(le: EmployerLetter, path: Path) -> None:
    c = _canvas(path, f"Letter {le.doc_id}")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, H - 60, le.employer_name)
    c.setFont("Helvetica", 10)
    _lines(c, 40, H - 90, [
        f"Date: {le.letter_date:%d/%m/%Y}",
        "To whom it may concern",
        f"This letter confirms that {le.employee_name} is employed by {le.employer_name}.",
        f"Employment type: {le.employment_type}",
        f"Gross annual salary: {le.gross_annual_salary}",
        f"Employed since: {le.employment_start:%d/%m/%Y}",
        f"Paid at this salary since: {le.salary_effective_from:%d/%m/%Y}",
        "Signed: (synthetic signature)" if le.signed else "Signed: (not signed)",
    ])
    _footer(c)
    c.save()


def write_bundle(bundle: Bundle, out_dir: Path) -> list[Path]:
    """Write PDFs and the ground-truth JSON for one case. Returns every file written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for p in bundle.case.payslips:
        f = out_dir / f"synth_{p.doc_id.removeprefix('synth_')}.pdf"
        render_payslip(p, f)
        files.append(f)
    for s in bundle.case.statements:
        f = out_dir / f"synth_{s.doc_id.removeprefix('synth_')}.pdf"
        render_statement(s, f)
        files.append(f)
    if bundle.case.employer_letter:
        le = bundle.case.employer_letter
        f = out_dir / f"synth_{le.doc_id.removeprefix('synth_')}.pdf"
        render_letter(le, f)
        files.append(f)
    truth = out_dir / f"synth_{bundle.scenario}_truth.json"
    truth.write_text(bundle.truth_json(), encoding="utf-8")
    files.append(truth)
    return files
