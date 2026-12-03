"""Guidance Category B (under six months with the employer): counted figure is the gross annual
salary at the application date, taken from the latest payslip."""
from fmdesk.models import Case
from fmdesk.rules.base import RuleContext, RuleResult, Status, money
from fmdesk.rules.months import full_months_with_employer, label, missing_months, payslip_month

RULE_ID = "FMSE-CAT-B-FIGURE"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    if case.category != "B":
        return ctx.make(RULE_ID, Status.CANNOT_TELL, "not applicable: case is not Category B")
    months = full_months_with_employer(case)
    if months is None:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "employment start date is not known (no employer letter)")
    if months >= 6:
        return ctx.make(RULE_ID, Status.DEFECT,
                        f"{months} full months with the employer: six months or more, so the Category A "
                        f"evidence period applies; adviser to review the category chosen",
                        refs=[f"{case.employer_letter.doc_id}#employment_start"])  # type: ignore[union-attr]
    miss = missing_months(case) or []
    if not case.payslips or miss:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "counted figure cannot be fixed until a payslip is present for every month since the start",
                        [f"payslip missing for {label(m)}" for m in miss])
    latest = max(case.payslips, key=lambda p: p.pay_date)
    return ctx.make(RULE_ID, Status.PASS,
                    f"counted annual figure {money(latest.annual_gross)}: gross annual salary at the "
                    f"application date per the latest payslip ({label(payslip_month(latest))}); "
                    f"{months} full months with the employer",
                    refs=[f"{latest.doc_id}#gross_pay"], figure=latest.annual_gross)
