"""P1: seeded synthetic FM-SE case generator with machine-readable ground truth.

Everything produced here is fictional. Each scenario plants known defects and records
the rule outcomes an adviser-facing checker is expected to report, so later steps (rules,
reconciliation, and eventually extraction) can be tested against it.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fmdesk.models import (
    BankStatement,
    Case,
    EmployerLetter,
    Payslip,
    Transaction,
)
from fmdesk.synth.names import DEBITS, EMPLOYERS, INSTITUTIONS, OTHER_PEOPLE, SPONSORS

SCHEMA_VERSION = 1
PENNY = Decimal("0.01")
RULES_A = ["FMSE-1A", "FMSE-1BB", "FMSE-28DAY", "FMSE-2A", "FMSE-2B", "FMSE-2C",
           "FMSE-CAT-A-FIGURE", "FMSE-1N", "FMSE-THRESHOLD"]
RULES_B = [r if r != "FMSE-CAT-A-FIGURE" else "FMSE-CAT-B-FIGURE" for r in RULES_A]


def q(x: Decimal) -> Decimal:
    return x.quantize(PENNY, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Recipe:
    description: str
    category: str = "A"
    annual_salary: int = 36000
    salary_before: int | None = None  # salary for the first three months (salary change)
    months_employed: int | None = None  # Category B: months with the employer
    drop_payslip: int | None = None  # index of required month whose payslip is omitted
    drop_statement: int | None = None  # index of month whose statement is omitted
    shift_months: int = 0  # evidence is for months this far in the past
    no_letter: bool = False
    bank_holder_other: bool = False
    joint_account: bool = False
    payslip_name_other: int | None = None
    mismatch_idx: int | None = None
    truncated_payer: bool = False
    no_employer_idx: int | None = None
    defects: tuple[str, ...] = ()
    expected_overrides: dict[str, str] = field(default_factory=dict)
    expected_figure: str | None = None
    expected_recon: dict[int, str] = field(default_factory=dict)  # month idx -> status
    recon_all: str | None = None


SCENARIOS: dict[str, Recipe] = {
    "good_a": Recipe("Category A, six months, everything consistent", expected_figure="36000.00"),
    "good_a_truncated_payer": Recipe(
        "Category A, bank shows a truncated payer name (not a defect)",
        truncated_payer=True, expected_figure="36000.00"),
    "good_a_joint": Recipe(
        "Category A, salary paid into a joint account (acceptable)",
        joint_account=True, expected_figure="36000.00"),
    "good_a_salary_change": Recipe(
        "Category A, salary rose after month three; counted figure is the lowest",
        annual_salary=36000, salary_before=30000, expected_figure="30000.00"),
    "good_b": Recipe(
        "Category B, three months with the employer", category="B", months_employed=3,
        expected_figure="36000.00"),
    "missing_month": Recipe(
        "Payslip for month 3 is missing", drop_payslip=2,
        defects=("payslip missing for required month 3",),
        expected_overrides={"FMSE-2A": "defect", "FMSE-CAT-A-FIGURE": "cannot_tell",
                            "FMSE-THRESHOLD": "cannot_tell"}),
    "missing_statement": Recipe(
        "Bank statement for month 4 is missing", drop_statement=3,
        defects=("bank statement missing for month 4",),
        expected_overrides={"FMSE-1A": "defect", "FMSE-2C": "defect", "FMSE-1N": "defect"},
        expected_figure="36000.00", expected_recon={3: "unmatched"}),
    "below_threshold": Recipe(
        "Annual salary of 24,000 is below the configured threshold", annual_salary=24000,
        defects=("salary below configured threshold",),
        expected_overrides={"FMSE-THRESHOLD": "defect"}, expected_figure="24000.00"),
    "amount_mismatch": Recipe(
        "Bank credit for month 5 is 150.00 less than the payslip net pay", mismatch_idx=4,
        defects=("payslip net pay differs from bank credit in month 5",),
        expected_overrides={"FMSE-2C": "defect", "FMSE-1N": "defect"},
        expected_figure="36000.00", expected_recon={4: "unmatched"}),
    "wrong_period": Recipe(
        "All evidence is for a period two months older than required", shift_months=2,
        defects=("evidence covers the wrong period", "evidence older than 28 days"),
        expected_overrides={"FMSE-2A": "defect", "FMSE-1A": "defect", "FMSE-28DAY": "defect",
                            "FMSE-CAT-A-FIGURE": "cannot_tell", "FMSE-THRESHOLD": "cannot_tell"}),
    "missing_letter": Recipe(
        "No employer letter supplied", no_letter=True,
        defects=("employer letter missing",),
        expected_overrides={"FMSE-2B": "defect"}, expected_figure="36000.00"),
    "name_mismatch": Recipe(
        "Bank account is in another person's name", bank_holder_other=True,
        defects=("account holder is not the sponsor",),
        expected_overrides={"FMSE-1A": "defect", "FMSE-2C": "defect", "FMSE-1N": "defect"},
        expected_figure="36000.00", recon_all="unmatched"),
    "payslip_name_mismatch": Recipe(
        "Payslip for month 2 is in a different name", payslip_name_other=1,
        defects=("payslip employee name differs from sponsor",),
        expected_overrides={"FMSE-2A": "defect"}, expected_figure="36000.00"),
    "no_employer_on_payslip": Recipe(
        "Payslip for month 6 shows no employer name and there is no authenticity letter",
        no_employer_idx=5, defects=("payslip shows no employer name",),
        expected_overrides={"FMSE-1BB": "defect"}, expected_figure="36000.00"),
}


@dataclass
class Bundle:
    scenario: str
    seed: int
    description: str
    case: Case
    planted_defects: list[str]
    expected_rule_outcomes: dict[str, str]
    expected: dict

    def truth(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION,
            "scenario": self.scenario,
            "seed": self.seed,
            "description": self.description,
            "synthetic": True,
            "case": self.case.model_dump(mode="json"),
            "planted_defects": self.planted_defects,
            "expected_rule_outcomes": self.expected_rule_outcomes,
            "expected": self.expected,
        }

    def truth_json(self) -> str:
        return json.dumps(self.truth(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _month_add(y: int, m: int, delta: int) -> tuple[int, int]:
    idx = y * 12 + (m - 1) + delta
    return idx // 12, idx % 12 + 1


def prev_months(app: date, n: int, shift: int = 0) -> list[tuple[int, int]]:
    """The n calendar months before the application month, oldest first (shifted back by `shift`)."""
    return [_month_add(app.year, app.month, -(n - i) - shift) for i in range(n)]


def last_working_day(y: int, m: int) -> date:
    d = date(*_month_add(y, m, 1), 1) - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _month_end(y: int, m: int) -> date:
    return date(*_month_add(y, m, 1), 1) - timedelta(days=1)


def generate_case(scenario: str, seed: int = 20261203) -> Bundle:
    recipe = SCENARIOS[scenario]
    rng = random.Random(f"{seed}:{scenario}")
    sponsor = rng.choice(SPONSORS)
    employer = rng.choice(EMPLOYERS)
    institution = rng.choice(INSTITUTIONS)
    sort_code = f"00-00-{rng.randint(10, 99)}"
    account = f"0000{rng.randint(1000, 9999)}"
    app_date = date(2026, 11, rng.randint(10, 18))
    case_id = f"synth_{scenario}_{seed}"
    cat = recipe.category

    n_months = recipe.months_employed or 6
    months = prev_months(app_date, n_months, recipe.shift_months)
    start_y, start_m = prev_months(app_date, n_months)[0]
    employment_start = date(start_y, start_m, 1) if cat == "B" else date(
        *_month_add(app_date.year, app_date.month, -24), 1)

    # Payslips
    payslips: list[Payslip] = []
    for i, (y, m) in enumerate(months):
        if recipe.drop_payslip == i:
            continue
        salary = recipe.salary_before if (recipe.salary_before and i < 3) else recipe.annual_salary
        gross = q(Decimal(salary) / 12)
        tax, ni = q(gross * Decimal("0.18")), q(gross * Decimal("0.08"))
        ded = tax + ni
        payslips.append(Payslip(
            doc_id=f"{case_id}_payslip_{y}-{m:02d}",
            employee_name=OTHER_PEOPLE[1] if recipe.payslip_name_other == i else sponsor,
            employer_name=None if recipe.no_employer_idx == i else employer,
            pay_period_start=date(y, m, 1), pay_period_end=_month_end(y, m),
            pay_date=last_working_day(y, m), gross_pay=gross, deductions=ded, net_pay=gross - ded,
        ))

    # Bank statements, one per month, running balance carried across months
    holders = [sponsor]
    if recipe.bank_holder_other:
        holders = [OTHER_PEOPLE[0]]
    elif recipe.joint_account:
        holders = [sponsor, OTHER_PEOPLE[0]]
    net_by_month = {(p.pay_period_start.year, p.pay_period_start.month): p for p in payslips}
    statements: list[BankStatement] = []
    balance = Decimal(rng.randint(1500, 2500))
    for i, (y, m) in enumerate(months):
        rows: list[tuple[date, int, str, Decimal]] = []
        # salary credit uses the payslip net (also when the payslip itself is absent, so
        # the bank still shows the money arriving)
        pay_date = last_working_day(y, m)
        ps = net_by_month.get((y, m))
        if ps is not None:
            net = ps.net_pay
        else:
            gross = q(Decimal(recipe.annual_salary) / 12)
            net = gross - q(gross * Decimal("0.18")) - q(gross * Decimal("0.08"))
        if recipe.mismatch_idx == i:
            net -= Decimal("150.00")
        desc = f"BGC {employer.upper()[:12]}" if recipe.truncated_payer else f"BGC {employer.upper()} SALARY"
        rows.append((pay_date, 0, desc, net))
        for k in range(5):
            day = rng.randint(1, 27)
            rows.append((date(y, m, day), 1 + k, rng.choice(DEBITS), -Decimal(rng.randint(30, 250))))
        rows.sort(key=lambda r: (r[0], r[1]))
        txns: list[Transaction] = []
        for ln, (d, _, text, amt) in enumerate(rows, start=1):
            balance += amt
            txns.append(Transaction(line=ln, page=(ln - 1) // 25 + 1, date=d, description=text,
                                    amount=amt, balance=balance))
        if recipe.drop_statement == i:
            continue
        statements.append(BankStatement(
            doc_id=f"{case_id}_stmt_{y}-{m:02d}", institution=institution,
            account_holders=holders, sort_code=sort_code, account_number=account,
            period_start=date(y, m, 1), period_end=_month_end(y, m),
            authenticity_evidence=True, transactions=txns))

    letter = None
    if not recipe.no_letter:
        eff = date(*months[3], 1) if recipe.salary_before else employment_start
        letter = EmployerLetter(
            doc_id=f"{case_id}_letter", employee_name=sponsor, employer_name=employer,
            letter_date=app_date - timedelta(days=5),
            gross_annual_salary=Decimal(recipe.annual_salary).quantize(PENNY),
            employment_start=employment_start, salary_effective_from=eff)

    case = Case(case_id=case_id, sponsor_name=sponsor, category=cat,  # type: ignore[arg-type]
                application_date=app_date, payslips=payslips, statements=statements,
                employer_letter=letter)

    rules = RULES_A if cat == "A" else RULES_B
    expected = {r: "pass" for r in rules}
    for k, v in recipe.expected_overrides.items():
        expected[k if cat == "A" else k.replace("CAT-A", "CAT-B")] = v
    recon = {}
    for p in payslips:
        idx = months.index((p.pay_period_start.year, p.pay_period_start.month))
        recon[p.doc_id] = recipe.recon_all or recipe.expected_recon.get(idx, "matched")
    # a payslip whose statement was dropped has no matching credit
    exp_block = {"counted_figure": recipe.expected_figure, "reconciliation": recon}
    return Bundle(scenario, seed, recipe.description, case, list(recipe.defects), expected, exp_block)


__all__ = ["SCENARIOS", "Bundle", "generate_case", "prev_months", "last_working_day", "replace"]
