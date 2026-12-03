"""Shared pieces for the optional hosted vision providers (Anthropic, Gemini).

These providers are OFF by default and only run when their API key environment variable is set.
The model only reads the page into JSON with a source region and confidence; it never decides a
rule outcome, calculates income or writes text (CLAUDE.md section 3, rule 1). Synthetic files
only: file names must start with synth_ (DATA_HANDLING.md)."""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from statistics import mean
from typing import Any

from pydantic import ValidationError

from fmdesk.extraction.fields import fields_for
from fmdesk.extraction.types import ExtractedDocument, ExtractionError
from fmdesk.models import BankStatement, EmployerLetter, Payslip

PROMPT_VERSION = "extract-v1"
SYSTEM = (
    "You read one page-set of a financial document into JSON. Copy values exactly as printed. "
    "Do not interpret, calculate, judge or advise. If a value is not shown, omit it. "
    "Dates as YYYY-MM-DD, money as plain decimal strings. For every value give the page and a "
    "bounding box [x0, top, x1, bottom] in PDF points (origin top-left) when you can, and a "
    "confidence between 0 and 1."
)
SHAPES = {
    "payslip": "data: employee_name, employer_name (null if not shown), pay_period_start, "
               "pay_period_end, pay_date, gross_pay, deductions, net_pay",
    "bank_statement": "data: institution, account_holders (list), sort_code, account_number, "
                      "period_start, period_end, transactions (list of line, page, date, "
                      "description, amount (credits positive, debits negative), balance)",
    "employer_letter": "data: employee_name, employer_name, letter_date, employment_type, "
                       "gross_annual_salary, employment_start, salary_effective_from, signed (boolean)",
}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string", "enum": list(SHAPES)},
        "data": {"type": "object"},
        "regions": {"type": "array", "items": {
            "type": "object",
            "properties": {"field": {"type": "string"}, "page": {"type": "integer"},
                           "bbox": {"type": "array", "items": {"type": "number"}},
                           "confidence": {"type": "number"}},
            "required": ["field"]}},
    },
    "required": ["doc_type", "data"],
}


def user_prompt() -> str:
    shapes = "\n".join(f"- {k}: {v}" for k, v in SHAPES.items())
    return ("Identify the document type and extract its fields.\n" + shapes +
            "\nAlso return regions: one entry per field name (transactions are named 'line N').")


def guard_file(path: Path) -> tuple[str, str]:
    if not path.name.startswith("synth_"):
        raise ExtractionError("hosted providers accept synthetic files only (file name must start with synth_)")
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return mime, base64.b64encode(path.read_bytes()).decode("ascii")


def document_from_payload(doc_id: str, payload: dict[str, Any], provider: str) -> ExtractedDocument:
    try:
        dtype = payload["doc_type"]
        data = dict(payload["data"])
        data["doc_id"] = doc_id
        if dtype == "payslip":
            model: Payslip | BankStatement | EmployerLetter = Payslip.model_validate(data)
        elif dtype == "bank_statement":
            data.setdefault("authenticity_evidence", True)
            model = BankStatement.model_validate(data)
        elif dtype == "employer_letter":
            model = EmployerLetter.model_validate(data)
        else:
            raise ExtractionError("document type not recognised")
    except (KeyError, ValidationError, TypeError) as e:
        raise ExtractionError(f"the model's output did not match the schema ({type(e).__name__})") from e
    regions = {r["field"]: r for r in payload.get("regions", []) if "field" in r}
    confs = [float(r["confidence"]) for r in regions.values() if r.get("confidence") is not None]

    def locate(name: str):
        r = regions.get(name)
        if not r:
            return 1, None
        bb = r.get("bbox")
        return int(r.get("page") or 1), (tuple(float(x) for x in bb) if bb and len(bb) == 4 else None)  # type: ignore[return-value]

    return ExtractedDocument(doc_id, dtype, provider, model,
                             fields_for(model, provider, locate, round(mean(confs), 3) if confs else None))
