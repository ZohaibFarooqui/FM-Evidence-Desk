"""Guidance Category A, salaried: the counted figure is the LOWEST gross annual salary shown
across the six monthly payslips."""
from fmdesk.models import Case
from fmdesk.rules.base import RuleContext, RuleResult, Status, money
from fmdesk.rules.months import label, missing_months, payslip_month, required_months

RULE_ID = "FMSE-CAT-A-FIGURE"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    if case.category != "A":
        return ctx.make(RULE_ID, Status.CANNOT_TELL, "not applicable: case is not Category A")
    miss = missing_months(case) or []
    if not case.payslips or miss:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "counted figure cannot be fixed until a payslip is present for every required month",
                        [f"payslip missing for {label(m)}" for m in miss])
    req = set(required_months(case) or [])
    slips = [p for p in case.payslips if payslip_month(p) in req]
    low = min(slips, key=lambda p: p.annual_gross)
    return ctx.make(RULE_ID, Status.PASS,
                    f"counted annual figure {money(low.annual_gross)}: the lowest gross annual salary "
                    f"across {len(slips)} payslips (lowest month {label(payslip_month(low))})",
                    refs=[f"{p.doc_id}#gross_pay" for p in slips], figure=low.annual_gross)
