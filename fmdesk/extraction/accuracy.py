"""Field-level accuracy of an extracted Case against the ground-truth Case (exact match after
normalisation: money and dates compared as values, names case/space-insensitively)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from fmdesk.models import Case


def _norm(v: object) -> object:
    if isinstance(v, Decimal):
        return v.quantize(Decimal("0.01"))
    if isinstance(v, str):
        return " ".join(v.lower().split())
    if isinstance(v, list):
        return [_norm(x) for x in v]
    return v


@dataclass
class Score:
    total: int = 0
    correct: int = 0
    wrong: list[str] = field(default_factory=list)
    by_type: dict[str, list[int]] = field(default_factory=dict)  # doc type -> [correct, total]

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0

    def add(self, dtype: str, label: str, truth: object, got: object) -> None:
        ok = _norm(truth) == _norm(got)
        self.total += 1
        self.correct += ok
        c = self.by_type.setdefault(dtype, [0, 0])
        c[0] += ok
        c[1] += 1
        if not ok:
            self.wrong.append(label)

    def merge(self, other: "Score") -> None:
        self.total += other.total
        self.correct += other.correct
        self.wrong += other.wrong
        for k, (c, t) in other.by_type.items():
            cur = self.by_type.setdefault(k, [0, 0])
            cur[0] += c
            cur[1] += t


PAYSLIP = ["employee_name", "employer_name", "pay_period_start", "pay_period_end", "pay_date",
           "gross_pay", "deductions", "net_pay"]
STATEMENT = ["institution", "account_holders", "sort_code", "account_number", "period_start", "period_end"]
TXN = ["date", "description", "amount", "balance", "page"]
LETTER = ["employee_name", "employer_name", "letter_date", "employment_type", "gross_annual_salary",
          "employment_start", "salary_effective_from", "signed"]


def score_case(got: Case, truth: Case) -> Score:
    s = Score()
    gp = {p.doc_id: p for p in got.payslips}
    for t in truth.payslips:
        g = gp.get(t.doc_id)
        for n in PAYSLIP:
            s.add("payslip", f"{t.doc_id}.{n}", getattr(t, n), getattr(g, n, None))
    gs = {x.doc_id: x for x in got.statements}
    for t in truth.statements:
        g = gs.get(t.doc_id)
        for n in STATEMENT:
            s.add("bank_statement", f"{t.doc_id}.{n}", getattr(t, n), getattr(g, n, None))
        gt = {x.line: x for x in g.transactions} if g else {}
        s.add("bank_statement", f"{t.doc_id}.transaction_count", len(t.transactions), len(gt))
        for tx in t.transactions:
            x = gt.get(tx.line)
            for n in TXN:
                s.add("bank_statement", f"{t.doc_id}.line {tx.line}.{n}", getattr(tx, n), getattr(x, n, None))
    if truth.employer_letter:
        for n in LETTER:
            s.add("employer_letter", f"{truth.employer_letter.doc_id}.{n}", getattr(truth.employer_letter, n),
                  getattr(got.employer_letter, n, None))
    # surplus documents are wrong too
    for extra in set(gp) - {p.doc_id for p in truth.payslips}:
        s.add("payslip", f"{extra}.unexpected", None, extra)
    for extra in set(gs) - {p.doc_id for p in truth.statements}:
        s.add("bank_statement", f"{extra}.unexpected", None, extra)
    return s
