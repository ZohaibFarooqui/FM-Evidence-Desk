"""FM-SE para 1(a), 1(aa): bank statement form, holder, period (solicitor to verify)."""
from fmdesk.models import Case
from fmdesk.reconcile.names import person_matches
from fmdesk.rules.base import RuleContext, RuleResult, Status
from fmdesk.rules.months import label, month_bounds, required_months

RULE_ID = "FMSE-1A"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    req = required_months(case)
    if req is None:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "required period cannot be fixed: employment start date is not known")
    if not case.statements:
        return ctx.make(RULE_ID, Status.DEFECT, "no bank statements supplied")
    items: list[str] = []
    refs: list[str] = []
    for s in case.statements:
        refs.append(f"{s.doc_id}#account_holders")
        if not any(person_matches(case.sponsor_name, h) for h in s.account_holders):
            items.append(f"{s.doc_id}: account holder ({', '.join(s.account_holders)}) does not include "
                         f"the named person")
        if not s.authenticity_evidence:
            items.append(f"{s.doc_id}: no authenticity evidence recorded (official stationery, bank "
                         f"letter or stamp)")
    for ym in req:
        start, end = month_bounds(ym)
        if not any(s.period_start <= start and s.period_end >= end for s in case.statements):
            items.append(f"no statement covers {label(ym)}")
    if items:
        return ctx.make(RULE_ID, Status.DEFECT,
                        f"{len(items)} problem(s) with the bank statements", items, refs)
    return ctx.make(RULE_ID, Status.PASS,
                    f"statements in the named person's name (or jointly) cover all {len(req)} required "
                    f"months and show authenticity evidence; for adviser review", refs=refs)
