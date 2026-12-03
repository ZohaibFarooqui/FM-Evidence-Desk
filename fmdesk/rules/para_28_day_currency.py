"""FM-SE para 1(l) (per guidance): evidence dated no more than 28 days before the application.

Day-count convention (solicitor to verify): days = application date minus evidence date;
28 is within the limit, 29 is outside. Dates are Europe/London calendar dates supplied with the case."""
from fmdesk.models import Case
from fmdesk.rules.base import RuleContext, RuleResult, Status

RULE_ID = "FMSE-28DAY"
LIMIT = 28


def check(case: Case, ctx: RuleContext) -> RuleResult:
    app = case.application_date
    pieces = []
    if case.payslips:
        p = max(case.payslips, key=lambda x: x.pay_date)
        pieces.append(("latest payslip", p.pay_date, f"{p.doc_id}#pay_date"))
    if case.statements:
        s = max(case.statements, key=lambda x: x.period_end)
        pieces.append(("latest statement", s.period_end, f"{s.doc_id}#period_end"))
    if not pieces:
        return ctx.make(RULE_ID, Status.CANNOT_TELL, "no dated evidence supplied")
    refs = [r for _, _, r in pieces]
    summary, bad, future = [], [], []
    for name, d, _ in pieces:
        days = (app - d).days
        summary.append(f"{name} dated {d:%d/%m/%Y}: {days} days before the application date")
        if days < 0:
            future.append(name)
        elif days > LIMIT:
            bad.append(f"{name} dated {d:%d/%m/%Y} is {days} days before the application date "
                       f"(limit {LIMIT})")
    if future:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "evidence is dated after the application date; check the dates", summary, refs)
    if bad:
        return ctx.make(RULE_ID, Status.DEFECT, "; ".join(bad), summary, refs)
    return ctx.make(RULE_ID, Status.PASS, f"evidence is within {LIMIT} days of the application date",
                    summary, refs)
