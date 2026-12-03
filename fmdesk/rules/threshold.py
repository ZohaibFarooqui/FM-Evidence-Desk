"""Compares the counted figure with the CONFIGURED threshold (data, with source). It reports the
arithmetic only; it is not a finding on the outcome of any application."""
from fmdesk.models import Case
from fmdesk.rules.base import RuleContext, RuleResult, Status, money

RULE_ID = "FMSE-THRESHOLD"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    fig_id = "FMSE-CAT-A-FIGURE" if case.category == "A" else "FMSE-CAT-B-FIGURE"
    fig = ctx.results.get(fig_id)
    if fig is None or fig.counted_figure is None:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        "no counted figure is available to compare with the threshold")
    t = ctx.ruleset.threshold_for(case.application_date, case.threshold_cohort)
    refs = fig.input_refs
    items = [f"threshold source: {t.source}"]
    if t.note:
        items.append(f"note: {t.note}")
    if fig.counted_figure < t.amount:
        return ctx.make(RULE_ID, Status.DEFECT,
                        f"counted figure {money(fig.counted_figure)} is below the configured threshold "
                        f"{money(t.amount)} ({t.cohort})", items, refs)
    return ctx.make(RULE_ID, Status.PASS,
                    f"counted figure {money(fig.counted_figure)} is at or above the configured threshold "
                    f"{money(t.amount)} ({t.cohort}); arithmetic only, adviser to review", items, refs)
