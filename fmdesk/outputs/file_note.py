"""P5: draft adviser file note. Plain templated text from facts, rule outcomes and the gap list.
No model writes any of it. It is for adviser review and sign-off and is not advice."""
from __future__ import annotations

from pathlib import Path

from fmdesk.pipeline import CaseRun
from fmdesk.report import LABELS

DISCLAIMER = "For adviser review and sign-off - not advice."


def render_file_note(run: CaseRun) -> str:
    case = run.case
    out: list[str] = [
        "DRAFT FILE NOTE", DISCLAIMER, "",
        "SYNTHETIC DATA ONLY. Rules are unreviewed (demo mode); every citation is for the solicitor to verify.", "",
        "Case details", "------------",
        f"- Case: {case.case_id}",
        f"- Named person: {case.sponsor_name}",
        f"- Guidance category (adviser's choice): {case.category}",
        f"- Application date: {case.application_date:%d/%m/%Y}",
        f"- Documents read: {len(case.payslips)} payslip(s), {len(case.statements)} statement(s), "
        f"{'1' if case.employer_letter else 'no'} employer letter; reader: {run.provider}",
        "", "Facts and sources", "-----------------"]
    for f in run.facts:
        p = f.provenance
        out.append(f"- {f.label}: {f.value}  [{p}]")
    out += ["", "Rule outcomes", "-------------"]
    for r in run.results:
        out.append(f"- {LABELS[r.status]} | {r.rule_id} | {r.title} | cites {r.citation}")
        out.append(f"    {r.message}")
        for i in r.items:
            out.append(f"    - {i}")
    out += ["", "Gap list", "--------"]
    if not run.gaps:
        out.append("- No gaps recorded against the rules in this slice.")
    for n, g in enumerate(run.gaps, 1):
        out.append(f"{n}. [{g.kind.upper()}] {g.text}")
        out.append(f"    rules {', '.join(g.rule_ids)}; {'; '.join(g.citations)}")
    out += ["", "Adviser sign-off", "----------------",
            "Adviser: ______________   Initials: ______   Date: ____/____/______", "",
            f"Reviewed and corrected by the adviser: yes / no.   {DISCLAIMER}", ""]
    return "\n".join(out)


def render_file_note_pdf(run: CaseRun, out: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas

    W, H = A4
    out.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(out), pagesize=A4, invariant=1, pageCompression=0)
    c.setTitle("Draft file note (synthetic data only)")
    y = H - 50
    c.setFont("Courier", 8)
    for raw in render_file_note(run).split("\n"):
        while True:
            line, raw = raw[:105], raw[105:]
            if y < 50:
                c.showPage()
                c.setFont("Courier", 8)
                y = H - 50
            c.drawString(40, y, line)
            y -= 11
            if not raw:
                break
            raw = "    " + raw
    c.save()
