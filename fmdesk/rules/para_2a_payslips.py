"""FM-SE para 2(a): payslips covering each month of the required period."""
from fmdesk.models import Case
from fmdesk.reconcile.names import person_matches
from fmdesk.rules.base import RuleContext, RuleResult, Status
from fmdesk.rules.months import label, payslip_month, required_months

RULE_ID = "FMSE-2A"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    req = required_months(case)
    if req is None:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "required months cannot be fixed: employment start date is not known")
    by_month = {payslip_month(p): p for p in case.payslips}
    items, refs = [], []
    for ym in req:
        p = by_month.get(ym)
        if p is None:
            items.append(f"payslip missing for {label(ym)}")
            continue
        refs.append(f"{p.doc_id}#pay_period")
        if not person_matches(case.sponsor_name, p.employee_name):
            items.append(f"{p.doc_id}: employee name '{p.employee_name}' differs from the named person")
    if items:
        return ctx.make(RULE_ID, Status.DEFECT,
                        f"{len(items)} problem(s) with the payslips for the {len(req)} required months",
                        items, refs)
    return ctx.make(RULE_ID, Status.PASS,
                    f"a payslip in the named person's name is present for each of the {len(req)} "
                    f"required months; for adviser review", refs=refs)
