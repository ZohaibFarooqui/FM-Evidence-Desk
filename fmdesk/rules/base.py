"""Rule result types and the context handed to every rule (plain Python, no LLM)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field

from fmdesk.models import Case
from fmdesk.reconcile.matching import ReconciliationResult


class Status(str, Enum):
    PASS = "pass"
    DEFECT = "defect"
    CANNOT_TELL = "cannot_tell"
    OUT_OF_SCOPE = "out_of_scope"


class RuleMeta(BaseModel):
    id: str
    title: str
    citation: str
    guidance_category: str
    review_status: str
    verify_note: str


class Threshold(BaseModel):
    cohort: str
    amount: Decimal
    effective_from: date
    effective_to: date | None = None
    source: str
    note: str = ""


class RuleSet(BaseModel):
    version: str
    effective_from: date
    rules: dict[str, RuleMeta]
    thresholds: list[Threshold]
    default_cohort: str

    @property
    def unreviewed(self) -> list[str]:
        return [r.id for r in self.rules.values() if r.review_status != "solicitor_reviewed"]

    def threshold_for(self, on: date, cohort: str | None) -> Threshold:
        cohort = cohort or self.default_cohort
        for t in self.thresholds:
            if t.cohort == cohort:
                return t
        raise KeyError(f"no threshold configured for cohort {cohort!r}")


class RuleResult(BaseModel):
    rule_id: str
    title: str
    citation: str
    status: Status
    message: str
    items: list[str] = Field(default_factory=list)  # itemised findings for the adviser
    input_refs: list[str] = Field(default_factory=list)  # "document_id#location" source facts
    ruleset_version: str
    review_status: str
    verify_note: str
    counted_figure: Decimal | None = None


class RuleContext:
    def __init__(self, ruleset: RuleSet, recon: ReconciliationResult):
        self.ruleset = ruleset
        self.recon = recon
        self.results: dict[str, RuleResult] = {}

    def make(self, rule_id: str, status: Status, message: str, items: list[str] | None = None,
             refs: list[str] | None = None, figure: Decimal | None = None) -> RuleResult:
        meta = self.ruleset.rules[rule_id]
        return RuleResult(
            rule_id=rule_id, title=meta.title, citation=meta.citation, status=status,
            message=message, items=items or [], input_refs=refs or [],
            ruleset_version=self.ruleset.version, review_status=meta.review_status,
            verify_note=meta.verify_note, counted_figure=figure)


def money(x: Decimal) -> str:
    return f"{x:,.2f}"
