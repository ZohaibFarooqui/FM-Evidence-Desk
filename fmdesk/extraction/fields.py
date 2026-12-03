"""Turn a typed document model into provenance-carrying fields."""
from __future__ import annotations

from typing import Callable

from fmdesk.extraction.types import DocModel, ExtractedField
from fmdesk.models import BankStatement, EmployerLetter, Payslip, Provenance

Locate = Callable[[str], tuple[int, tuple[float, float, float, float] | None]]


def _fmt(v: object) -> str:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y")  # type: ignore[no-any-return]
    return str(v)


def doc_type_of(model: DocModel) -> str:
    return {Payslip: "payslip", BankStatement: "bank_statement",
            EmployerLetter: "employer_letter"}[type(model)]


def fields_for(model: DocModel, provider: str, locate: Locate | None = None,
               confidence: float | None = None) -> list[ExtractedField]:
    """locate(name) -> (page, bbox); names are field names or 'line N'."""
    locate = locate or (lambda _n: (1, None))
    dtype = doc_type_of(model)
    out: list[ExtractedField] = []

    def add(name: str, value: object) -> None:
        page, bbox = locate(name)
        out.append(ExtractedField(
            doc_id=model.doc_id, doc_type=dtype, name=name, value=_fmt(value),
            provenance=Provenance(document_id=model.doc_id, page=page, location=name, bbox=bbox),
            confidence=confidence, provider=provider))

    if isinstance(model, Payslip):
        for n in ("employee_name", "employer_name", "pay_period_start", "pay_period_end",
                  "pay_date", "gross_pay", "deductions", "net_pay"):
            v = getattr(model, n)
            add(n, "(not shown)" if v is None else v)
    elif isinstance(model, BankStatement):
        for n in ("institution", "account_holders", "sort_code", "account_number",
                  "period_start", "period_end"):
            add(n, getattr(model, n))
        for t in model.transactions:
            page, bbox = locate(f"line {t.line}")
            out.append(ExtractedField(
                doc_id=model.doc_id, doc_type=dtype, name=f"line {t.line}",
                value=f"{t.date:%d/%m/%Y} | {t.description} | {t.amount} | {t.balance}",
                provenance=Provenance(document_id=model.doc_id, page=t.page or page,
                                      location=f"line {t.line}", bbox=bbox),
                confidence=confidence, provider=provider))
    else:
        for n in ("employee_name", "employer_name", "letter_date", "employment_type",
                  "gross_annual_salary", "employment_start", "salary_effective_from", "signed"):
            add(n, getattr(model, n))
    return out
