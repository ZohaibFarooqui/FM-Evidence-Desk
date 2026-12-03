"""Structured case data: the shape a later extraction step (P2) must also produce.

Money is Decimal, dates are calendar dates (Europe/London), and every document carries
a document id so that every fact can cite its source (document, page, field or line).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class Provenance(BaseModel):
    document_id: str
    page: int = 1
    location: str  # field name ("net_pay") or line ("line 7")
    bbox: tuple[float, float, float, float] | None = None  # x0, top, x1, bottom (PDF points, top-left origin)

    def __str__(self) -> str:
        return f"{self.document_id} p.{self.page} {self.location}"


class Fact(BaseModel):
    fact_id: str
    label: str
    value: str
    provenance: Provenance


class Payslip(BaseModel):
    doc_id: str
    employee_name: str
    employer_name: str | None  # None when the payslip does not show an employer
    pay_period_start: date
    pay_period_end: date
    pay_date: date
    gross_pay: Decimal  # monthly gross for the period
    deductions: Decimal
    net_pay: Decimal
    pay_frequency: Literal["monthly"] = "monthly"

    @property
    def annual_gross(self) -> Decimal:
        return self.gross_pay * 12


class Transaction(BaseModel):
    line: int
    page: int = 1
    date: date
    description: str
    amount: Decimal  # credits positive, debits negative
    balance: Decimal


class BankStatement(BaseModel):
    doc_id: str
    institution: str
    account_holders: list[str]
    sort_code: str
    account_number: str
    period_start: date
    period_end: date
    authenticity_evidence: bool  # official stationery / bank letter / stamp on every page
    transactions: list[Transaction] = Field(default_factory=list)


class EmployerLetter(BaseModel):
    doc_id: str
    employee_name: str
    employer_name: str
    letter_date: date
    gross_annual_salary: Decimal
    employment_start: date
    salary_effective_from: date  # start of the period paid at this level
    employment_type: str = "permanent"
    signed: bool = True


class Case(BaseModel):
    case_id: str
    sponsor_name: str
    category: Literal["A", "B"]  # Home Office guidance category (adviser's choice)
    application_date: date
    payslips: list[Payslip] = Field(default_factory=list)
    statements: list[BankStatement] = Field(default_factory=list)
    employer_letter: EmployerLetter | None = None
    authenticity_letter_doc: str | None = None  # id of a letter covering payslip authenticity
    other_income_categories: list[str] = Field(default_factory=list)  # e.g. ["C", "F"]
    threshold_cohort: str | None = None  # None = the ruleset default cohort
