"""Adviser-facing report: facts with sources, rule findings with citations, gap list.

Wording rule: findings say evidence is present, missing or inconsistent. The report gives no
advice and takes no view on the outcome of any application."""
from __future__ import annotations

import re

from pydantic import BaseModel

from fmdesk.models import Case, Fact, Provenance
from fmdesk.reconcile.matching import ReconciliationResult, reconcile
from fmdesk.rules.base import RuleResult, Status, money
from fmdesk.rules.months import label, payslip_month

LABELS = {
    Status.PASS: "PASS",
    Status.DEFECT: "DEFECT",
    Status.CANNOT_TELL: "CANNOT TELL",
    Status.OUT_OF_SCOPE: "OUT OF SCOPE",
}
MISSING_WORDS = ("missing", "no statement", "no employer letter", "no bank statements",
                 "not shown", "no authenticity", "no payslips", "no credit")


class Gap(BaseModel):
    kind: str  # missing | inconsistent | cannot_tell | manual_check
    rule_id: str  # first rule that raised the finding
    citation: str  # its citation
    text: str
    rule_ids: list[str] = []  # every rule that raised the same underlying finding
    citations: list[str] = []


def facts_for(case: Case, recon: ReconciliationResult | None = None) -> list[Fact]:
    recon = recon or reconcile(case)
    by_slip = recon.by_payslip()
    facts: list[Fact] = []
    for p in sorted(case.payslips, key=lambda x: x.pay_date):
        def f(label_: str, value: str, loc: str) -> None:
            facts.append(Fact(fact_id=f"{p.doc_id}#{loc}", label=label_, value=value,
                              provenance=Provenance(document_id=p.doc_id, page=1, location=loc)))
        f("employer on payslip", p.employer_name or "(not shown)", "employer_name")
        f("pay date", f"{p.pay_date:%d/%m/%Y}", "pay_date")
        f("gross pay", money(p.gross_pay), "gross_pay")
        f("net pay", money(p.net_pay), "net_pay")
        m = by_slip.get(p.doc_id)
        if m and m.credits:
            for c in m.credits:
                facts.append(Fact(
                    fact_id=f"{c.provenance.document_id}#{c.provenance.location}",
                    label="bank credit matched to net pay", provenance=c.provenance,
                    value=f"{money(c.amount)} on {c.date:%d/%m/%Y} '{c.description}' ({m.status.value})"))
    le = case.employer_letter
    if le:
        for lab, val, loc in [
            ("letter: gross annual salary", money(le.gross_annual_salary), "gross_annual_salary"),
            ("letter: employment start", f"{le.employment_start:%d/%m/%Y}", "employment_start"),
            ("letter: employer", le.employer_name, "employer_name"),
        ]:
            facts.append(Fact(fact_id=f"{le.doc_id}#{loc}", label=lab, value=val,
                              provenance=Provenance(document_id=le.doc_id, page=1, location=loc)))
    return facts


_STMT_COVERS = re.compile(r"no statement covers (\d{2})/(\d{4})")
_STMT_PAYDATE = re.compile(r"payslip_(\d{4})-(\d{2}): no bank statement supplied covering")


def _finding_key(kind: str, text: str) -> str:
    """Identify the underlying finding so that two rules raising it give one gap-list item."""
    m = _STMT_COVERS.search(text)
    if m:
        return f"missing_statement:{m.group(2)}-{m.group(1)}"
    m = _STMT_PAYDATE.search(text)
    if m:
        return f"missing_statement:{m.group(1)}-{m.group(2)}"
    return f"{kind}:{' '.join(text.lower().split())}"


def _add(gaps: dict[str, Gap], kind: str, r: RuleResult, text: str) -> None:
    key = _finding_key(kind, text)
    g = gaps.get(key)
    if g is None:
        gaps[key] = Gap(kind=kind, rule_id=r.rule_id, citation=r.citation, text=text,
                        rule_ids=[r.rule_id], citations=[r.citation])
    elif r.rule_id not in g.rule_ids:
        g.rule_ids.append(r.rule_id)
        g.citations.append(r.citation)


def build_gaps(results: list[RuleResult]) -> list[Gap]:
    """One gap-list item per underlying finding; every rule that raised it is kept on the item."""
    gaps: dict[str, Gap] = {}
    for r in results:
        if r.status == Status.DEFECT:
            for text in (r.items or [r.message]):
                kind = "missing" if any(w in text.lower() for w in MISSING_WORDS) else "inconsistent"
                _add(gaps, kind, r, text)
        elif r.status == Status.CANNOT_TELL:
            _add(gaps, "cannot_tell", r, r.message)
        elif r.status == Status.OUT_OF_SCOPE:
            _add(gaps, "manual_check", r, r.message)
    return list(gaps.values())


def case_report(case: Case, results: list[RuleResult], scenario: str = "", truth=None) -> str:
    recon = reconcile(case)
    out: list[str] = []
    bar = "=" * 78
    out += [bar, f"CASE {case.case_id}" + (f"   scenario: {scenario}" if scenario else "")]
    if truth is not None:
        out.append(f"({truth.description})")
    out += [f"Category {case.category} | application date {case.application_date:%d/%m/%Y} | "
            f"named person: {case.sponsor_name}", "SYNTHETIC DATA ONLY", bar, "", "FACTS AND SOURCES", "-" * 17]
    facts = facts_for(case, recon)
    if not facts:
        out.append("  (no facts)")
    for p in sorted(case.payslips, key=lambda x: x.pay_date):
        m = recon.by_payslip()[p.doc_id]
        out.append(f"  Payslip {label(payslip_month(p))}: gross {money(p.gross_pay)}, net {money(p.net_pay)}, "
                   f"paid {p.pay_date:%d/%m/%Y}  [{p.doc_id} p.1]")
        if m.credits:
            for c in m.credits:
                out.append(f"      bank credit {money(c.amount)} on {c.date:%d/%m/%Y} "
                           f"[{c.provenance}] -> {m.status.value.upper()}")
        else:
            out.append(f"      no bank credit matched -> {m.status.value.upper()} ({m.reason_code})")
    if case.employer_letter:
        le = case.employer_letter
        out.append(f"  Employer letter: gross annual salary {money(le.gross_annual_salary)}, employed "
                   f"since {le.employment_start:%d/%m/%Y}  [{le.doc_id} p.1]")
    else:
        out.append("  Employer letter: not supplied")
    out.append(f"  Statements supplied: {len(case.statements)}; payslips supplied: {len(case.payslips)}")

    out += ["", "RULE FINDINGS", "-" * 13]
    for r in results:
        out.append(f"  [{LABELS[r.status]:<12}] {r.rule_id}  {r.title}")
        out.append(f"      cites: {r.citation}")
        out.append(f"      {r.message}")
        for i in r.items:
            out.append(f"        - {i}")
        if r.input_refs:
            more = f" (+{len(r.input_refs) - 2} more)" if len(r.input_refs) > 2 else ""
            out.append(f"      sources: {', '.join(r.input_refs[:2])}{more}")
        else:
            out.append("      sources: (none)")
    gaps = build_gaps(results)
    out += ["", "GAP LIST", "-" * 8]
    if not gaps:
        out.append("  No gaps recorded against the rules in this slice.")
    for n, g in enumerate(gaps, 1):
        out.append(f"  {n}. [{g.kind.upper()}] {g.text}")
        out.append(f"       rules {', '.join(g.rule_ids)}; {'; '.join(g.citations)}")
    if truth is not None:
        diffs = [f"{k}: expected {v}, got {results_by_id(results).get(k)}"
                 for k, v in truth.expected_rule_outcomes.items() if results_by_id(results).get(k) != v]
        out += ["", "Ground truth check (synthetic data): " + (
            f"all {len(truth.expected_rule_outcomes)} rule outcomes agree with the planted defects "
            f"({', '.join(truth.planted_defects) or 'none planted'})" if not diffs
            else "DISAGREEMENT " + "; ".join(diffs))]
    out += ["", "NOTES FOR THE ADVISER", "-" * 21,
            "  - These are evidence findings (present, missing, inconsistent) for you to review. The tool",
            "    gives no advice and takes no view on the outcome of any application.",
            "  - Every rule citation is UNREVIEWED: solicitor to verify before any real use (demo mode).",
            "  - Reconciliation tolerances and the required-month window are configuration and",
            "    simplifications, listed in the rule data files.",
            "  - Synthetic data only. Do not use real client documents with this tool.", ""]
    return "\n".join(out)


def results_by_id(results: list[RuleResult]) -> dict[str, str]:
    return {r.rule_id: r.status.value for r in results}
