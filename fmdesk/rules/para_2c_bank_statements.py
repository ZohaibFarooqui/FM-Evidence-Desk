"""FM-SE para 2(c): bank statements for the same periods showing the salary paid in."""
from fmdesk.models import Case
from fmdesk.reconcile.matching import Status as MatchStatus
from fmdesk.rules.base import RuleContext, RuleResult, Status

RULE_ID = "FMSE-2C"


def evidence_refs(ctx: RuleContext) -> list[str]:
    refs: list[str] = []
    for m in ctx.recon.matches:
        refs.append(f"{m.payslip_net_provenance.document_id}#{m.payslip_net_provenance.location}")
        refs += [f"{c.provenance.document_id}#{c.provenance.location}" for c in m.credits]
    return refs


def check(case: Case, ctx: RuleContext) -> RuleResult:
    if not ctx.recon.matches:
        return ctx.make(RULE_ID, Status.CANNOT_TELL, "no payslips to match against bank credits")
    refs = evidence_refs(ctx)
    bad = [m for m in ctx.recon.matches if m.status == MatchStatus.UNMATCHED]
    amb = [m for m in ctx.recon.matches if m.status == MatchStatus.AMBIGUOUS]
    if bad:
        items = [f"{m.payslip_id}: {m.reason}" for m in bad]
        items += [f"{m.payslip_id}: ambiguous, {m.reason}" for m in amb]
        return ctx.make(RULE_ID, Status.DEFECT,
                        f"{len(bad)} payslip(s) have no acceptable matching bank credit", items, refs)
    if amb:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        f"{len(amb)} payslip(s) have more than one possible bank credit; adviser to choose",
                        [f"{m.payslip_id}: {m.reason}" for m in amb], refs)
    return ctx.make(RULE_ID, Status.PASS,
                    f"each of the {len(ctx.recon.matches)} payslips has a matching credit (net pay, date "
                    f"window and payer) in an account in the named person's name; for adviser review",
                    refs=refs)
