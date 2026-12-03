"""Extraction types. Extraction only reads documents into structured facts with provenance;
it never decides a rule outcome (CLAUDE.md section 3, rule 1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from fmdesk.models import BankStatement, Case, EmployerLetter, Payslip, Provenance

DocModel = Payslip | BankStatement | EmployerLetter
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


class ExtractionError(RuntimeError):
    """A document could not be read into structured facts (message is safe to show; it
    never contains extracted values)."""


class Line(BaseModel):
    text: str
    page: int
    bbox: tuple[float, float, float, float]


class ExtractedField(BaseModel):
    doc_id: str
    doc_type: str  # payslip | bank_statement | employer_letter
    name: str
    value: str
    provenance: Provenance
    confidence: float | None = None
    provider: str


@dataclass
class ExtractedDocument:
    doc_id: str
    doc_type: str
    provider: str
    model: DocModel
    fields: list[ExtractedField] = field(default_factory=list)


class ExtractionProvider(Protocol):
    name: str

    def extract(self, path: Path) -> ExtractedDocument: ...


@dataclass
class CaseContext:
    """Adviser-supplied facts that are not read from documents."""
    case_id: str
    sponsor_name: str
    category: str
    application_date: object  # datetime.date
    statement_authenticity: bool = True


@dataclass
class ExtractionResult:
    case: Case
    documents: list[ExtractedDocument]
    fields: list[ExtractedField]
    errors: list[str]
