"""P5: indexed evidence bundle - one PDF: an index page, then the documents in order."""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from fmdesk.extraction.types import IMAGE_SUFFIXES
from fmdesk.models import BankStatement, EmployerLetter, Payslip
from fmdesk.pipeline import CaseRun

W, H = A4
ROLE_ORDER = {"Employer letter": 0, "Payslip": 1, "Bank statement": 2}


@dataclass
class BundleEntry:
    doc_id: str
    role: str
    covers: str
    pages: int
    start_page: int  # page number in the bundle (the index is page 1)
    source: Path


def _as_pdf_bytes(path: Path) -> bytes:
    if path.suffix.lower() in IMAGE_SUFFIXES:
        from PIL import Image
        buf = io.BytesIO()
        with Image.open(path) as im:
            im.convert("RGB").save(buf, format="PDF", resolution=150)
        return buf.getvalue()
    return path.read_bytes()


def _describe(model: object) -> tuple[str, str, tuple]:
    if isinstance(model, Payslip):
        return ("Payslip", f"pay period {model.pay_period_start:%d/%m/%Y} to {model.pay_period_end:%d/%m/%Y}",
                (1, model.pay_period_start))
    if isinstance(model, BankStatement):
        return ("Bank statement", f"statement period {model.period_start:%d/%m/%Y} to {model.period_end:%d/%m/%Y}",
                (2, model.period_start))
    assert isinstance(model, EmployerLetter)
    return ("Employer letter", f"letter dated {model.letter_date:%d/%m/%Y}; salary level since "
            f"{model.salary_effective_from:%d/%m/%Y}", (0, model.letter_date))


def _index_pdf(run: CaseRun, entries: list[BundleEntry], total: int) -> bytes:
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=A4, invariant=1, pageCompression=0)
    c.setTitle("Evidence bundle index")
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, H - 56, "EVIDENCE BUNDLE - INDEX")
    c.setFont("Helvetica", 9)
    case = run.case
    y = H - 78
    for t in [f"Case {case.case_id}   |   named person: {case.sponsor_name}   |   category {case.category}",
              f"Application date {case.application_date:%d/%m/%Y}   |   {len(entries)} document(s), {total} pages",
              "SYNTHETIC DATA ONLY. Prepared for adviser review; the adviser checks and signs off."]:
        c.drawString(40, y, t)
        y -= 13
    y -= 10
    c.setFont("Helvetica-Bold", 9)
    for x, h in [(40, "No."), (68, "Document"), (250, "Role"), (330, "Periods covered"), (W - 70, "Page")]:
        c.drawString(x, y, h)
    y -= 4
    c.line(40, y, W - 40, y)
    y -= 13
    c.setFont("Helvetica", 7.5)
    for n, e in enumerate(entries, 1):
        c.drawString(40, y, str(n))
        c.drawString(68, y, e.doc_id[-38:] if len(e.doc_id) > 38 else e.doc_id)
        c.drawString(250, y, e.role)
        c.drawString(330, y, e.covers)
        c.drawString(W - 70, y, str(e.start_page) if e.pages == 1 else f"{e.start_page}-{e.start_page + e.pages - 1}")
        y -= 12
        if y < 60:
            c.showPage()
            c.setFont("Helvetica", 7.5)
            y = H - 50
    c.setFont("Helvetica", 7)
    c.drawString(40, 24, "SYNTHETIC SAMPLE - FICTIONAL DATA - NOT A REAL DOCUMENT")
    c.save()
    return buf.getvalue()


def _stamp(n: int, total: int) -> bytes:
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=A4, invariant=1, pageCompression=0)
    c.setFont("Helvetica", 7)
    c.drawRightString(W - 40, 36, f"Bundle page {n} of {total}")
    c.save()
    return buf.getvalue()


def build_bundle(run: CaseRun, out: Path) -> list[BundleEntry]:
    models = {m.doc_id: m for m in [*run.case.payslips, *run.case.statements,
                                    *([run.case.employer_letter] if run.case.employer_letter else [])]}
    items = []
    for doc_id, model in models.items():
        role, covers, sort = _describe(model)
        items.append((sort, doc_id, role, covers))
    items.sort(key=lambda t: (t[0][0], t[0][1], t[1]))
    sources = {i[1]: _as_pdf_bytes(run.files[i[1]]) for i in items}
    counts = {k: len(PdfReader(io.BytesIO(v)).pages) for k, v in sources.items()}
    total = 1 + sum(counts.values())
    entries: list[BundleEntry] = []
    nxt = 2
    for _, doc_id, role, covers in items:
        entries.append(BundleEntry(doc_id, role, covers, counts[doc_id], nxt, run.files[doc_id]))
        nxt += counts[doc_id]
    w = PdfWriter()
    pages = list(PdfReader(io.BytesIO(_index_pdf(run, entries, total - 1))).pages)
    for e in entries:
        pages += list(PdfReader(io.BytesIO(sources[e.doc_id])).pages)
    for n, page in enumerate(pages, 1):
        added = w.add_page(page)
        added.merge_page(PdfReader(io.BytesIO(_stamp(n, len(pages)))).pages[0])
    w.add_metadata({"/Title": "Evidence bundle (synthetic data only)", "/Producer": "FM Evidence Desk"})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        w.write(fh)
    return entries
