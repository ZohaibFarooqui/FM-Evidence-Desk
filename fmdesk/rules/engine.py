"""Runs the rules in a fixed order over a case. Refuses unreviewed rule sets outside demo mode."""
from __future__ import annotations

from fmdesk.models import Case
from fmdesk.reconcile.matching import reconcile
from fmdesk.rules import (
    cat_a_salaried,
    cat_b_short_service,
    gross_vs_net,
    out_of_scope,
    para_1a_bank_statement_form,
    para_1bb_payslip_form,
    para_2a_payslips,
    para_2b_employer_letter,
    para_2c_bank_statements,
    para_28_day_currency,
    threshold,
)
from fmdesk.rules.base import RuleContext, RuleResult, RuleSet
from fmdesk.rules.loader import load_ruleset


class UnreviewedRuleSetError(RuntimeError):
    pass


def build_context(case: Case, ruleset: RuleSet | None = None) -> RuleContext:
    return RuleContext(ruleset or load_ruleset(), reconcile(case))


def run_rules(case: Case, ruleset: RuleSet | None = None, demo_mode: bool = False) -> list[RuleResult]:
    rs = ruleset or load_ruleset()
    if rs.unreviewed and not demo_mode:
        raise UnreviewedRuleSetError(
            f"rule set {rs.version} has {len(rs.unreviewed)} unreviewed rules; solicitor review is "
            f"required before use outside demo mode")
    ctx = RuleContext(rs, reconcile(case))
    figure = cat_a_salaried if case.category == "A" else cat_b_short_service
    order = [para_1a_bank_statement_form, para_1bb_payslip_form, para_28_day_currency,
             para_2a_payslips, para_2b_employer_letter, para_2c_bank_statements, figure,
             gross_vs_net, threshold]
    results: list[RuleResult] = []
    for mod in order:
        r = mod.check(case, ctx)
        ctx.results[r.rule_id] = r
        results.append(r)
    results += out_of_scope.check_all(case, ctx)
    return results
