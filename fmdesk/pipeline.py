"""extract -> reconcile -> rules -> gaps for one folder or set of files (demo mode only)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fmdesk.extraction.assemble import DOC_SUFFIXES, context_from_truth, extract_files
from fmdesk.extraction.types import CaseContext, ExtractionError, ExtractionProvider, ExtractionResult
from fmdesk.report import Gap, build_gaps, facts_for
from fmdesk.reconcile.matching import ReconciliationResult, reconcile
from fmdesk.models import Fact
from fmdesk.rules.base import RuleResult
from fmdesk.rules.engine import run_rules


@dataclass
class CaseRun:
    extraction: ExtractionResult
    results: list[RuleResult]
    gaps: list[Gap]
    recon: ReconciliationResult
    facts: list[Fact]
    files: dict[str, Path]  # document id -> source file
    provider: str

    @property
    def case(self):  # noqa: ANN201
        return self.extraction.case


def run_files(files: list[Path], provider: ExtractionProvider, ctx: CaseContext) -> CaseRun:
    ext = extract_files(files, provider, ctx)
    # rules run in demo mode: every rule is unreviewed (CLAUDE.md section 9)
    results = run_rules(ext.case, demo_mode=True)
    recon = reconcile(ext.case)
    by_id = {f.stem: f for f in files}
    return CaseRun(ext, results, build_gaps(results), recon, facts_for(ext.case, recon),
                   {d.doc_id: by_id[d.doc_id] for d in ext.documents}, getattr(provider, "name", "?"))


def run_folder(folder: Path, provider: ExtractionProvider, ctx: CaseContext | None = None) -> CaseRun:
    ctx = ctx or context_from_truth(folder)
    if ctx is None:
        raise ExtractionError("case details (sponsor name, category, application date) are required")
    files = [f for f in folder.iterdir() if f.suffix.lower() in DOC_SUFFIXES and f.name.startswith("synth_")]
    return run_files(sorted(files), provider, ctx)
