"""Field parsing for payslips, bank statements and employer letters from text lines.

Shared by the text-layer provider and the OCR provider. Deterministic, no model involved.
Every field remembers the page and bounding box of the line it was read from."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from fmdesk.extraction.fields import fields_for
from fmdesk.extraction.types import ExtractedDocument, ExtractionError, Line
from fmdesk.models import BankStatement, EmployerLetter, Payslip, Transaction

_DATE = r"(\d{2}/\d{2}/\d{4})"
_MONEY = r"(-?[\d,]+(?:\.\d+)?)"
_TXN = re.compile(rf"^(\d+)\s+{_DATE}\s+(.*?)\s+{_MONEY}\s+{_MONEY}$")


def _d(s: str) -> date:
    try:
        return datetime.strptime(s, "%d/%m/%Y").date()
    except ValueError as e:
        raise ExtractionError("a date could not be read") from e


def _m(s: str) -> Decimal:
    try:
        return Decimal(s.replace(",", ""))
    except InvalidOperation as e:
        raise ExtractionError("an amount could not be read") from e


def classify(lines: list[Line]) -> str:
    text = "\n".join(ln.text for ln in lines).lower()
    if "account statement" in text:
        return "bank_statement"
    if re.search(r"^\s*payslip\b", text, re.M):
        return "payslip"
    if "gross annual salary" in text or "to whom it may concern" in text:
        return "employer_letter"
    raise ExtractionError("document type not recognised (not a payslip, bank statement or employer letter)")


class _Finder:
    def __init__(self, lines: list[Line]):
        self.lines = lines
        self.where: dict[str, Line] = {}

    def grab(self, name: str, pattern: str, group: int = 1, flags: int = re.I) -> str:
        rx = re.compile(pattern, flags)
        for ln in self.lines:
            m = rx.search(ln.text.strip())
            if m:
                self.where.setdefault(name, ln)
                return m.group(group).strip()
        raise ExtractionError(f"field '{name}' not found")

    def locate(self, name: str):
        ln = self.where.get(name)
        return (ln.page, ln.bbox) if ln else (1, None)


def parse_lines(doc_id: str, lines: list[Line], provider: str,
                confidence: float | None = None) -> ExtractedDocument:
    lines = [ln for ln in lines if ln.text.strip()]
    dtype = classify(lines)
    f = _Finder(lines)
    if dtype == "payslip":
        employer = f.grab("employer_name", r"^Employer:\s*(.+)$")
        a, b = (_d(x) for x in re.split(r"\s+to\s+", f.grab("pay_period_start", r"^Pay period:\s*(.+)$")))
        f.where["pay_period_end"] = f.where["pay_period_start"]
        model: Payslip | BankStatement | EmployerLetter = Payslip(
            doc_id=doc_id, employee_name=f.grab("employee_name", r"^Employee:\s*(.+)$"),
            employer_name=None if employer.lower().startswith("(not shown") else employer,
            pay_period_start=a, pay_period_end=b,
            pay_date=_d(f.grab("pay_date", rf"^Pay date:\s*{_DATE}")),
            gross_pay=_m(f.grab("gross_pay", rf"^Gross pay:\s*{_MONEY}")),
            deductions=_m(f.grab("deductions", rf"^Total deductions:\s*{_MONEY}")),
            net_pay=_m(f.grab("net_pay", rf"^Net pay:\s*{_MONEY}")))
    elif dtype == "bank_statement":
        inst = f.grab("institution", r"^(.*?)\s+-\s+ACCOUNT STATEMENT")
        holders = [h.strip() for h in f.grab("account_holders", r"^Account holder\(s\):\s*(.+)$").split(",")]
        sort_code = f.grab("sort_code", r"Sort code\s+(\d{2}-\d{2}-\d{2})")
        f.where["account_number"] = f.where["sort_code"]
        acct = f.grab("account_number", r"Account\s+(\d{6,12})\b")
        per = f.grab("period_start", rf"^Statement period:\s*{_DATE}\s+to\s+{_DATE}", 0)
        d1, d2 = re.findall(_DATE, per)
        f.where["period_end"] = f.where["period_start"]
        txns: list[Transaction] = []
        where: dict[str, Line] = {}
        for ln in lines:
            m = _TXN.match(ln.text.strip())
            if m and ln.page is not None:
                txns.append(Transaction(line=int(m.group(1)), page=ln.page, date=_d(m.group(2)),
                                        description=m.group(3).strip(), amount=_m(m.group(4)),
                                        balance=_m(m.group(5))))
                where[f"line {m.group(1)}"] = ln
        f.where.update(where)
        model = BankStatement(
            doc_id=doc_id, institution=inst, account_holders=holders, sort_code=sort_code,
            account_number=acct, period_start=_d(d1), period_end=_d(d2),
            authenticity_evidence=True, transactions=txns)
    else:
        emp = f.grab("employer_name", r"^This letter confirms that\s+(.+?)\s+is employed by\s+(.+?)\.?$", 2)
        who = f.grab("employee_name", r"^This letter confirms that\s+(.+?)\s+is employed by\s+")
        model = EmployerLetter(
            doc_id=doc_id, employee_name=who, employer_name=emp,
            letter_date=_d(f.grab("letter_date", rf"^Date:\s*{_DATE}")),
            employment_type=f.grab("employment_type", r"^Employment type:\s*(.+)$"),
            gross_annual_salary=_m(f.grab("gross_annual_salary", rf"^Gross annual salary:\s*{_MONEY}")),
            employment_start=_d(f.grab("employment_start", rf"^Employed since:\s*{_DATE}")),
            salary_effective_from=_d(f.grab("salary_effective_from",
                                            rf"^Paid at this salary since:\s*{_DATE}")),
            signed="not signed" not in f.grab("signed", r"^(Signed:.*)$").lower())
    return ExtractedDocument(doc_id, dtype, provider, model,
                             fields_for(model, provider, f.locate, confidence))
