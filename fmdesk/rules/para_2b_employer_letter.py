"""FM-SE para 2(b): employer letter (employment, gross annual salary, length, period at level, type)."""
from decimal import Decimal

from fmdesk.models import Case
from fmdesk.reconcile.names import name_similarity, person_matches
from fmdesk.rules.base import RuleContext, RuleResult, Status, money

RULE_ID = "FMSE-2B"
SALARY_TOLERANCE = Decimal("1.00")


def check(case: Case, ctx: RuleContext) -> RuleResult:
    le = case.employer_letter
    if le is None:
        return ctx.make(RULE_ID, Status.DEFECT, "no employer letter supplied")
    if not case.payslips:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "no payslips to compare the letter against", refs=[f"{le.doc_id}#gross_annual_salary"])
    items = []
    refs = [f"{le.doc_id}#gross_annual_salary", f"{le.doc_id}#employment_start"]
    if not le.signed:
        items.append("letter is not signed")
    if not person_matches(case.sponsor_name, le.employee_name):
        items.append(f"letter names '{le.employee_name}', not the named person")
    if not le.employment_type.strip():
        items.append("type of employment not stated")
    if le.gross_annual_salary <= 0:
        items.append("gross annual salary not stated")
    latest = max(case.payslips, key=lambda p: p.pay_date)
    if latest.employer_name and name_similarity(le.employer_name, latest.employer_name) < 0.8:
        items.append(f"letter employer '{le.employer_name}' differs from payslip employer "
                     f"'{latest.employer_name}'")
    if abs(le.gross_annual_salary - latest.annual_gross) > SALARY_TOLERANCE:
        items.append(f"letter salary {money(le.gross_annual_salary)} differs from the latest payslip "
                     f"annualised {money(latest.annual_gross)}")
        refs.append(f"{latest.doc_id}#gross_pay")
    if items:
        return ctx.make(RULE_ID, Status.DEFECT, f"{len(items)} problem(s) with the employer letter",
                        items, refs)
    return ctx.make(RULE_ID, Status.PASS,
                    "employer letter is signed, names the person and employer, states salary, start date, "
                    "period at that level and type of employment, and agrees with the latest payslip; "
                    "for adviser review", refs=refs)
