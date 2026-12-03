"""Gross versus net (guidance cites FM-SE para 1(n); solicitor to verify, may be 1(k)):
gross counts only where the statements show the full net amount for the payslip; otherwise
only the net amount can be evidenced."""
from fmdesk.models import Case
from fmdesk.reconcile.matching import Status as MatchStatus
from fmdesk.rules.base import RuleContext, RuleResult, Status

RULE_ID = "FMSE-1N"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    if not ctx.recon.matches:
        return ctx.make(RULE_ID, Status.CANNOT_TELL, "no payslips to compare with bank credits")
    refs = [f"{m.payslip_net_provenance.document_id}#net_pay" for m in ctx.recon.matches]
    unmatched = [m for m in ctx.recon.matches if m.status == MatchStatus.UNMATCHED]
    amb = [m for m in ctx.recon.matches if m.status == MatchStatus.AMBIGUOUS]
    if unmatched:
        return ctx.make(RULE_ID, Status.DEFECT,
                        f"for {len(unmatched)} payslip(s) the statements do not show the full net amount, so "
                        f"only the net amount (not the gross) is evidenced",
                        [f"{m.payslip_id}: {m.reason}" for m in unmatched], refs)
    if amb:
        return ctx.make(RULE_ID, Status.CANNOT_TELL,
                        f"{len(amb)} payslip(s) are ambiguous; gross-versus-net basis cannot be stated",
                        [f"{m.payslip_id}: {m.reason}" for m in amb], refs)
    return ctx.make(RULE_ID, Status.PASS,
                    f"statements show the full net amount for all {len(ctx.recon.matches)} payslips, "
                    f"so the gross basis is evidenced; for adviser review", refs=refs)
