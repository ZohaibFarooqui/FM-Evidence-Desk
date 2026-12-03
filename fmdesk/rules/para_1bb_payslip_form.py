"""FM-SE para 1(bb): formal payslips showing the employer's name, or an authenticity letter."""
from fmdesk.models import Case
from fmdesk.rules.base import RuleContext, RuleResult, Status

RULE_ID = "FMSE-1BB"


def check(case: Case, ctx: RuleContext) -> RuleResult:
    if not case.payslips:
        return ctx.make(RULE_ID, Status.CANNOT_TELL, "no payslips to assess")
    lacking = [p for p in case.payslips if not p.employer_name]
    if not lacking:
        return ctx.make(RULE_ID, Status.PASS,
                        f"all {len(case.payslips)} payslips show the employer's name",
                        refs=[f"{p.doc_id}#employer_name" for p in case.payslips])
    refs = [f"{p.doc_id}#employer_name" for p in lacking]
    if case.authenticity_letter_doc:
        return ctx.make(RULE_ID, Status.PASS,
                        f"{len(lacking)} payslip(s) show no employer name; an authenticity letter "
                        f"({case.authenticity_letter_doc}) was supplied; adviser to confirm it is on headed "
                        f"paper and signed by a senior official", refs=refs)
    return ctx.make(RULE_ID, Status.DEFECT,
                    f"{len(lacking)} payslip(s) show no employer name and no authenticity letter was supplied",
                    [f"{p.doc_id}: employer name not shown" for p in lacking], refs)
