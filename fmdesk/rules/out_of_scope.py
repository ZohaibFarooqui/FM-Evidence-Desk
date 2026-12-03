"""Categories this slice does not evaluate return an explicit out_of_scope result, never silence."""
from fmdesk.models import Case
from fmdesk.rules.base import RuleContext, RuleResult, Status

NAMES = {
    "C": "non-employment income", "D": "cash savings", "E": "pension",
    "F": "self-employment", "G": "specified companies",
}


def check_all(case: Case, ctx: RuleContext | None) -> list[RuleResult]:
    if ctx is None:
        return []
    out = []
    for cat in case.other_income_categories:
        out.append(ctx.make(
            f"FMSE-OOS-{cat}", Status.OUT_OF_SCOPE,
            f"Category {cat} ({NAMES.get(cat, 'other')}) is not covered by this tool version; "
            f"the adviser must check this evidence manually"))
    return out
