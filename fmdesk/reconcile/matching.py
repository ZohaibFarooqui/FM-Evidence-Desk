"""P4: match each payslip's net pay to a bank credit.

Deterministic code only. Ambiguity is reported, never resolved. Every credit carries the
provenance (statement id, page, line) of the line it came from.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from itertools import combinations
from pathlib import Path

import yaml
from pydantic import BaseModel

from fmdesk.models import BankStatement, Case, Payslip, Provenance, Transaction
from fmdesk.reconcile.names import name_similarity, person_matches

CONFIG_PATH = Path(__file__).with_name("config.yaml")


class Status(str, Enum):
    MATCHED = "matched"
    UNMATCHED = "unmatched"
    AMBIGUOUS = "ambiguous"


class CreditRef(BaseModel):
    provenance: Provenance
    date: date
    amount: Decimal
    description: str


class PayslipMatch(BaseModel):
    payslip_id: str
    pay_date: date
    net_pay: Decimal
    payslip_net_provenance: Provenance
    status: Status
    reason_code: str
    reason: str
    credits: list[CreditRef] = []
    split: bool = False
    difference: Decimal | None = None  # candidate amount minus net pay, for amount_differs


class ReconciliationResult(BaseModel):
    employer_name: str | None
    matches: list[PayslipMatch]

    def by_payslip(self) -> dict[str, PayslipMatch]:
        return {m.payslip_id: m for m in self.matches}


def load_config(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def expected_employer(case: Case) -> str | None:
    if case.employer_letter:
        return case.employer_letter.employer_name
    names = Counter(p.employer_name for p in case.payslips if p.employer_name)
    return names.most_common(1)[0][0] if names else None


class _Credit:
    def __init__(self, stmt: BankStatement, txn: Transaction, holder_ok: bool):
        self.stmt, self.txn, self.holder_ok = stmt, txn, holder_ok
        self.key = f"{stmt.doc_id}#{txn.line}"

    def ref(self) -> CreditRef:
        return CreditRef(
            provenance=Provenance(document_id=self.stmt.doc_id, page=self.txn.page,
                                  location=f"line {self.txn.line}"),
            date=self.txn.date, amount=self.txn.amount, description=self.txn.description)


def _holder_ok(case: Case, stmt: BankStatement) -> bool:
    return any(person_matches(case.sponsor_name, h) for h in stmt.account_holders)


def _match_one(case: Case, p: Payslip, credits: list[_Credit], employer: str | None,
               cfg: dict) -> tuple[Status, str, str, list[_Credit], bool, Decimal | None]:
    tol = Decimal(cfg["amount_tolerance"])
    lo = p.pay_date - timedelta(days=cfg["date_window_days_before"])
    hi = p.pay_date + timedelta(days=cfg["date_window_days_after"])
    covered = any(s.period_start <= p.pay_date <= s.period_end for s in case.statements)
    if not covered:
        return (Status.UNMATCHED, "no_statement_for_date",
                f"no bank statement supplied covering the pay date {p.pay_date:%d/%m/%Y}", [], False, None)

    in_window = [c for c in credits if lo <= c.txn.date <= hi]
    if employer:
        named = [c for c in in_window
                 if name_similarity(c.txn.description, employer, cfg["min_truncation_chars"])
                 >= cfg["payer_name_threshold"]]
    else:
        named = in_window
    exact = [c for c in named if abs(c.txn.amount - p.net_pay) <= tol]
    good = [c for c in exact if c.holder_ok]
    if len(good) == 1:
        return Status.MATCHED, "exact", "one credit matches net pay, date window and payer", good, False, None
    if len(good) > 1:
        return (Status.AMBIGUOUS, "several_candidate_credits",
                f"{len(good)} credits fit the amount, date window and payer; adviser to choose",
                good, False, None)
    if exact:
        return (Status.UNMATCHED, "account_not_in_sponsor_name",
                "a matching credit exists only in an account not held by the sponsor",
                exact, False, None)

    max_split = cfg["max_split_credits"]
    holder_named = [c for c in named if c.holder_ok]
    if max_split >= 2:
        combos = [pair for pair in combinations(holder_named, 2)
                  if abs(sum((c.txn.amount for c in pair), Decimal("0")) - p.net_pay) <= tol]
        if len(combos) == 1:
            return (Status.MATCHED, "split", "net pay arrived as two credits that sum to the net pay",
                    list(combos[0]), True, None)
        if len(combos) > 1:
            return (Status.AMBIGUOUS, "several_split_combinations",
                    "several pairs of credits sum to the net pay", list({c for pr in combos for c in pr}),
                    True, None)
    if holder_named:
        nearest = min(holder_named, key=lambda c: abs(c.txn.amount - p.net_pay))
        diff = nearest.txn.amount - p.net_pay
        return (Status.UNMATCHED, "amount_differs",
                f"credit of {nearest.txn.amount} from the employer is in the date window but differs "
                f"from net pay {p.net_pay} by {abs(diff)}", [nearest], False, abs(diff))
    return (Status.UNMATCHED, "no_credit_in_window",
            f"no credit from the employer within the date window around {p.pay_date:%d/%m/%Y}",
            [], False, None)


def reconcile(case: Case, config: dict | None = None) -> ReconciliationResult:
    cfg = config or load_config()
    employer = expected_employer(case)
    credits = [
        _Credit(s, t, _holder_ok(case, s))
        for s in case.statements for t in s.transactions if t.amount > 0
    ]
    raw = [(p, *_match_one(case, p, credits, employer, cfg)) for p in case.payslips]

    # one credit matched by several payslips is ambiguous for all of them
    users: dict[str, list[int]] = defaultdict(list)
    for i, (_, status, _, _, cs, _, _) in enumerate(raw):
        if status == Status.MATCHED:
            for c in cs:
                users[c.key].append(i)
    shared = {i for idxs in users.values() if len(idxs) > 1 for i in idxs}

    matches: list[PayslipMatch] = []
    for i, (p, status, code, reason, cs, split, diff) in enumerate(raw):
        if i in shared:
            status, code = Status.AMBIGUOUS, "credit_matches_several_payslips"
            reason = "the same bank credit fits more than one payslip; adviser to resolve"
        matches.append(PayslipMatch(
            payslip_id=p.doc_id, pay_date=p.pay_date, net_pay=p.net_pay,
            payslip_net_provenance=Provenance(document_id=p.doc_id, page=1, location="net_pay"),
            status=status, reason_code=code, reason=reason,
            credits=[c.ref() for c in cs], split=split, difference=diff))
    return ReconciliationResult(employer_name=employer, matches=matches)
