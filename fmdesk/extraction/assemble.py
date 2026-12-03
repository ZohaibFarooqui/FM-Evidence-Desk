"""Assemble the same Case structure the reconciliation and rules consume, from extracted documents."""
from __future__ import annotations

from pathlib import Path

from fmdesk.extraction.fake import load_truth_case
from fmdesk.extraction.types import (
    CaseContext, ExtractedDocument, ExtractionError, ExtractionProvider, ExtractionResult,
    IMAGE_SUFFIXES,
)
from fmdesk.models import BankStatement, Case, EmployerLetter, Payslip

DOC_SUFFIXES = {".pdf"} | IMAGE_SUFFIXES


def context_from_truth(folder: Path) -> CaseContext | None:
    c = load_truth_case(folder)
    if c is None:
        return None
    return CaseContext(c.case_id, c.sponsor_name, c.category, c.application_date)


def assemble_case(docs: list[ExtractedDocument], ctx: CaseContext) -> Case:
    payslips = sorted((d.model for d in docs if isinstance(d.model, Payslip)), key=lambda p: p.pay_date)
    stmts = sorted((d.model for d in docs if isinstance(d.model, BankStatement)),
                   key=lambda s: s.period_start)
    for s in stmts:
        s.authenticity_evidence = ctx.statement_authenticity
    letters = [d.model for d in docs if isinstance(d.model, EmployerLetter)]
    return Case(case_id=ctx.case_id, sponsor_name=ctx.sponsor_name, category=ctx.category,  # type: ignore[arg-type]
                application_date=ctx.application_date, payslips=payslips, statements=stmts,  # type: ignore[arg-type]
                employer_letter=letters[0] if letters else None)


def extract_files(files: list[Path], provider: ExtractionProvider, ctx: CaseContext) -> ExtractionResult:
    docs: list[ExtractedDocument] = []
    errors: list[str] = []
    for f in sorted(files):
        try:
            docs.append(provider.extract(f))
        except ExtractionError as e:
            errors.append(f"{f.name}: {e}")
    fields = [fld for d in docs for fld in d.fields]
    return ExtractionResult(assemble_case(docs, ctx), docs, fields, errors)


def extract_folder(folder: Path, provider: ExtractionProvider,
                   context: CaseContext | None = None) -> ExtractionResult:
    ctx = context or context_from_truth(folder)
    if ctx is None:
        raise ExtractionError("case details (sponsor name, category, application date) are required")
    files = [f for f in folder.iterdir() if f.suffix.lower() in DOC_SUFFIXES and f.name.startswith("synth_")]
    return extract_files(files, provider, ctx)
