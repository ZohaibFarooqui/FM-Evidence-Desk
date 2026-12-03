"""Pure helpers for the demo web app: UK date handling, period explanations, pre-fill from a
scenario's truth file and the plain-English client request. No I/O beyond the synthetic generator.

Wording rule: describe documents as present or missing. Never advise and never predict an outcome."""
from __future__ import annotations

import re
from datetime import date, timedelta

from fmdesk.models import Case
from fmdesk.rules.base import RuleResult, Status
from fmdesk.rules.months import first_full_month, payslip_month, required_months, window_months
from fmdesk.synth import SCENARIOS, generate_case

LIMIT_DAYS = 28  # mirrors fmdesk.rules.para_28_day_currency.LIMIT (solicitor to verify)
DATE_HELP = "Enter the date as DD/MM/YYYY, for example 01/12/2026 for 1 December 2026."
Month = tuple[int, int]
_MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                "October", "November", "December"]
_SHORT = [m[:3] for m in _MONTH_NAMES]
_NUMERIC = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$")
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_WORDS = re.compile(r"^(\d{1,2}) ([A-Za-z]+) (\d{4})$")


def parse_uk_date(text: str) -> date:
    """Day-first parsing: 12/01/2026 is 12 January. ISO (YYYY-MM-DD) is also accepted for API use."""
    s = (text or "").strip()
    try:
        if m := _ISO.match(s):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _NUMERIC.match(s):
            return date(int(m[3]), int(m[2]), int(m[1]))
        if m := _WORDS.match(s):
            name = m[2].lower()
            for i, full in enumerate(_MONTH_NAMES, 1):
                if name in (full.lower(), full[:3].lower()):
                    return date(int(m[3]), i, int(m[1]))
    except ValueError:
        pass
    raise ValueError(f"'{s}' is not a valid date. {DATE_HELP}")


def format_uk_date(d: date) -> str:
    return f"{d.day} {_SHORT[d.month - 1]} {d.year}"


def month_name(ym: Month, with_year: bool = True) -> str:
    return f"{_MONTH_NAMES[ym[1] - 1]} {ym[0]}" if with_year else _MONTH_NAMES[ym[1] - 1]


def month_range_label(req: list[Month]) -> str:
    first, last = req[0], req[-1]
    if first[0] == last[0]:
        return f"{_SHORT[first[1] - 1]}–{_SHORT[last[1] - 1]} {first[0]}"
    return f"{_SHORT[first[1] - 1]} {first[0]}–{_SHORT[last[1] - 1]} {last[0]}"


def month_end(ym: Month) -> date:
    y, m = (ym[0] + (ym[1] == 12), ym[1] % 12 + 1)
    return date(y, m, 1) - timedelta(days=1)


def _names(missing: list[Month], req: list[Month]) -> list[str]:
    return [month_name(m) for m in missing]


def _short_list(names: list[str], same_year: bool) -> str:
    shown = [n.rsplit(" ", 1)[0] if same_year else n for n in names]
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def explain_period(application_date: date, category: str, employment_start: date | None,
                   payslip_months: list[Month], statement_months: list[Month],
                   latest_payslip: date | None = None, latest_statement: date | None = None) -> dict:
    """Explain which months the evidence must cover for this application date, and what is absent."""
    shown = format_uk_date(application_date)
    base = window_months(application_date)
    req: list[Month] | None = base
    if category == "B":
        req = None if employment_start is None else [m for m in base if m >= first_full_month(employment_start)]
    out: dict = {"application_date_display": shown, "required_label": None, "required_months": [],
                 "missing_payslips": [], "missing_statements": [], "stale": False, "ok": False, "text": ""}
    if req is None:
        out["text"] = (f"With an application date of {shown}, the required months for Category B depend on the "
                       "employment start date on the employer letter, which is not known yet.")
        return out
    if not req:
        out["text"] = f"With an application date of {shown} there are no full months of employment to cover yet."
        return out
    have_p, have_s = set(payslip_months), set(statement_months)
    mp = [m for m in req if m not in have_p]
    ms = [m for m in req if m not in have_s]
    out.update(required_label=month_range_label(req), required_months=[
        {"label": month_name(m, False), "year": m[0], "month": m[1], "payslip": m in have_p,
         "statement": m in have_s} for m in req],
        missing_payslips=_names(mp, req), missing_statements=_names(ms, req))
    same_year = req[0][0] == req[-1][0]
    text = f"With an application date of {shown} the required months are {out['required_label']}."
    parts = []
    if mp:
        parts.append(f"{_short_list(out['missing_payslips'], same_year)} "
                     f"{'is' if len(mp) == 1 else 'are'} missing from the payslips")
    if ms:
        parts.append(f"{_short_list(out['missing_statements'], same_year)} "
                     f"{'is' if len(ms) == 1 else 'are'} missing from the bank statements")
    if mp and mp == ms:
        parts = [f"{_short_list(out['missing_payslips'], same_year)} "
                 f"{'is' if len(mp) == 1 else 'are'} missing from both the payslips and the bank statements"]
    if parts:
        text += " " + "; ".join(parts) + "."
    stale = []
    for name, d in (("payslip", latest_payslip), ("bank statement", latest_statement)):
        if d is None:
            continue
        days = (application_date - d).days
        if days > LIMIT_DAYS:
            stale.append(f"The newest {name} is dated {format_uk_date(d)}, which is {days} days before the "
                         f"application date; the rules in this demo look for evidence dated within "
                         f"{LIMIT_DAYS} days.")
        elif days < 0:
            stale.append(f"The newest {name} is dated {format_uk_date(d)}, after the application date; "
                         "check the date.")
    if stale:
        text += " " + " ".join(stale)
    elif not parts:
        text += " Every required month has a payslip and a bank statement."
    out.update(text=text, stale=bool(stale), ok=not parts and not stale)
    return out


def explain_period_for_case(case: Case) -> dict:
    start = case.employer_letter.employment_start if case.employer_letter else None
    return explain_period(
        case.application_date, case.category, start,
        [payslip_month(p) for p in case.payslips],
        [(s.period_start.year, s.period_start.month) for s in case.statements],
        max((p.pay_date for p in case.payslips), default=None),
        max((s.period_end for s in case.statements), default=None))


# ---- pre-fill ------------------------------------------------------------------------------
def prefill_from_truth(truth: dict) -> dict:
    c = truth["case"] if "case" in truth else truth
    d = date.fromisoformat(str(c["application_date"]))
    return {"sponsor_name": c["sponsor_name"], "category": c["category"],
            "application_date": f"{d:%d/%m/%Y}", "application_date_display": format_uk_date(d),
            "scenario": None, "case_id": c.get("case_id")}


_SET_NAME = re.compile(r"^synth_(?P<scn>[a-z0-9_]+?)_(?P<seed>\d{6,10})_")
_SCN_TRUTH = re.compile(r"^synth_(?P<scn>[a-z0-9_]+)_truth\.json$")


def scenario_of(filenames: list[str]) -> tuple[str, int] | None:
    for n in filenames:
        if m := _SET_NAME.match(n):
            if m["scn"] in SCENARIOS:
                return m["scn"], int(m["seed"])
    return None


def prefill_for_filenames(filenames: list[str]) -> dict | None:
    """A synthetic set is named synth_<scenario>_<seed>_...; the generator is deterministic, so the
    same truth the scenario was built from is recovered without reading the files."""
    found = scenario_of(filenames)
    if found is None:
        return None
    scn, seed = found
    bundle = generate_case(scn, seed)
    pre = prefill_from_truth({"case": bundle.case.model_dump(mode="json")})
    pre["scenario"] = scn
    return pre


def months_from_filenames(filenames: list[str]) -> tuple[list[Month], list[Month], bool]:
    pays, stmts, letter = [], [], False
    for n in filenames:
        if m := re.search(r"_payslip_(\d{4})-(\d{2})", n):
            pays.append((int(m[1]), int(m[2])))
        elif m := re.search(r"_stmt_(\d{4})-(\d{2})", n):
            stmts.append((int(m[1]), int(m[2])))
        elif n.endswith(("_letter.pdf", "_letter.png", "_letter.jpg")):
            letter = True
    return pays, stmts, letter


# ---- client request --------------------------------------------------------------------------
def _first_name(full: str) -> str:
    return full.split()[0] if full.split() else "there"


def build_client_request(case: Case, results: list[RuleResult]) -> str:
    """A polite message listing documents that are absent. It asks for documents only: no advice."""
    req = required_months(case) or []
    have_p = {payslip_month(p) for p in case.payslips}
    have_s = {(s.period_start.year, s.period_start.month) for s in case.statements}
    by_id = {r.rule_id: r for r in results}
    asks: list[str] = []
    for m in req:
        if m not in have_p:
            asks.append(f"your payslip for {month_name(m)}")
    for m in req:
        if m not in have_s:
            asks.append(f"your bank statement for {month_name(m)}")
    if case.employer_letter is None:
        asks.append("a signed letter from your employer on company paper, confirming your job and salary")
    for p in case.payslips:
        if p.employer_name is None:
            asks.append(f"a copy of your payslip for {month_name(payslip_month(p))} that shows your "
                        "employer's name, if you have one")
    r28 = by_id.get("FMSE-28DAY")
    if r28 is not None and r28.status == Status.DEFECT:
        asks.append("your most recent payslip and bank statement, as the latest ones we have are older")
    r2a = by_id.get("FMSE-2A")
    if r2a is not None:
        for i in r2a.items:
            if "differs from the named person" in i:
                m = re.search(r"payslip_(\d{4})-(\d{2})", i)
                if m:
                    asks.append(f"a payslip in your own name for {month_name((int(m[1]), int(m[2])))}, "
                                "as the one we have shows a different name")
    r2c = by_id.get("FMSE-2C")
    if r2c is not None and any("not include the named person" in i or "differs" in i for i in r2c.items):
        if not any("bank statement" in a for a in asks):
            asks.append("bank statements for the account your salary is paid into, in your name")
    seen: set[str] = set()
    asks = [a for a in asks if not (a in seen or seen.add(a))]
    other = any(r.status == Status.DEFECT and r.rule_id in ("FMSE-1N",) for r in results)
    if not asks and not other:
        return ""
    lines = [f"Hello {_first_name(case.sponsor_name)},", "",
             "Thank you for the documents you have sent so far. To finish preparing your file, "
             "we still need the following:", ""]
    lines += [f"  {n}. Please send {a}." for n, a in enumerate(asks, 1)] if asks else []
    if other:
        lines += ([""] if asks else []) + ["We will also be in touch about one or two points in the "
                                           "documents we already hold."]
    lines += ["", "You can reply to this message with the documents attached. If any of them is hard to get, "
              "just tell us and we can talk it through.", "",
              "This message is a request for documents only and is not advice on your application.",
              "", "Kind regards"]
    return "\n".join(lines)
