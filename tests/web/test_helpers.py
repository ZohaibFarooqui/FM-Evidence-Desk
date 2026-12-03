import json
from datetime import date

import pytest

from fmdesk.rules.engine import run_rules
from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.web.helpers import (
    build_client_request,
    explain_period,
    explain_period_for_case,
    format_uk_date,
    parse_uk_date,
    prefill_for_filenames,
    prefill_from_truth,
)
from tests import guardrails as g


# ---- date parsing: UK day-first --------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("12/01/2026", date(2026, 1, 12)),     # 12 January, never 1 December
    ("01/12/2026", date(2026, 12, 1)),
    ("1/12/2026", date(2026, 12, 1)),
    (" 1-12-2026 ", date(2026, 12, 1)),
    ("1.12.2026", date(2026, 12, 1)),
    ("2026-12-01", date(2026, 12, 1)),     # ISO still accepted (API clients)
    ("1 Dec 2026", date(2026, 12, 1)),
    ("1 December 2026", date(2026, 12, 1)),
])
def test_parse_uk_date_is_day_first(text, expected):
    assert parse_uk_date(text) == expected


@pytest.mark.parametrize("bad", ["", "31/02/2026", "13/13/2026", "12/01/26", "tomorrow", "2026/12/01x"])
def test_parse_uk_date_rejects_bad_input_with_a_helpful_message(bad):
    with pytest.raises(ValueError, match="DD/MM/YYYY"):
        parse_uk_date(bad)


def test_format_uk_date_has_no_zero_padding():
    assert format_uk_date(date(2026, 12, 1)) == "1 Dec 2026"
    assert format_uk_date(date(2026, 1, 12)) == "12 Jan 2026"


# ---- period explanation ----------------------------------------------------------------------
def months(*ym):
    return list(ym)


FULL = [(2026, m) for m in range(5, 12)]


def test_explain_period_names_required_months_and_the_missing_one():
    ex = explain_period(date(2026, 12, 1), "A", None,
                        payslip_months=[(2026, m) for m in range(6, 11)],
                        statement_months=[(2026, m) for m in range(6, 12)])
    assert ex["required_label"] == "Jun–Nov 2026"
    assert ex["application_date_display"] == "1 Dec 2026"
    assert ex["missing_payslips"] == ["November 2026"] and ex["missing_statements"] == []
    assert ex["text"].startswith("With an application date of 1 Dec 2026 the required months are Jun–Nov 2026")
    assert "November is missing from the payslips" in ex["text"]
    assert ex["ok"] is False


def test_explain_period_all_present():
    ex = explain_period(date(2026, 12, 1), "A", None, [(2026, m) for m in range(6, 12)],
                        [(2026, m) for m in range(6, 12)])
    assert ex["ok"] is True and "missing" not in ex["text"]


def test_explain_period_across_a_year_boundary():
    ex = explain_period(date(2027, 2, 3), "A", None, [], [])
    assert ex["required_label"] == "Aug 2026–Jan 2027"
    assert "August 2026" in ex["missing_payslips"] and "January 2027" in ex["missing_statements"]


def test_explain_period_flags_evidence_that_is_too_old():
    ex = explain_period(date(2026, 12, 1), "A", None, [(2026, m) for m in range(5, 11)],
                        [(2026, m) for m in range(5, 11)], latest_statement=date(2026, 10, 31))
    assert ex["stale"] is True
    assert "31 Oct 2026" in ex["text"] and "31 days" in ex["text"] and "28" in ex["text"]


def test_explain_period_category_b_is_trimmed_by_employment_start():
    ex = explain_period(date(2026, 11, 13), "B", date(2026, 7, 15), [(2026, 8), (2026, 9), (2026, 10)],
                        [(2026, 8), (2026, 9), (2026, 10)])
    assert ex["required_label"] == "Aug–Oct 2026" and ex["ok"] is True


def test_explain_period_category_b_without_start_date_says_so():
    ex = explain_period(date(2026, 11, 13), "B", None, [], [])
    assert ex["required_label"] is None and "employer letter" in ex["text"]


def test_explain_period_for_case_matches_the_rules():
    c = generate_case("missing_month").case
    ex = explain_period_for_case(c)
    assert ex["missing_payslips"] == ["July 2026"] and ex["missing_statements"] == []


# ---- pre-fill from the truth file ------------------------------------------------------------
def test_prefill_from_truth_uses_uk_format():
    b = generate_case("good_a")
    pre = prefill_from_truth(json.loads(b.truth_json()))
    assert pre["sponsor_name"] == b.case.sponsor_name and pre["category"] == "A"
    assert pre["application_date"] == f"{b.case.application_date:%d/%m/%Y}"
    assert pre["application_date_display"] == format_uk_date(b.case.application_date)


@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_prefill_for_filenames_finds_every_scenario(scenario):
    b = generate_case(scenario)
    names = [f"{b.case.case_id}_payslip_2026-05.pdf", f"{b.case.case_id}_letter.pdf"]
    pre = prefill_for_filenames(names)
    assert pre is not None and pre["scenario"] == scenario
    assert pre["sponsor_name"] == b.case.sponsor_name and pre["category"] == b.case.category


def test_prefill_for_filenames_returns_none_for_unknown_sets():
    assert prefill_for_filenames(["synth_other_thing.pdf"]) is None
    assert prefill_for_filenames([]) is None


@pytest.mark.parametrize("scenario", ["good_a", "good_a_joint", "good_a_salary_change", "good_a_truncated_payer", "good_b"])
def test_prefilled_good_scenarios_have_complete_periods(scenario):
    c = generate_case(scenario).case
    assert explain_period_for_case(c)["ok"] is True


# ---- client request text ---------------------------------------------------------------------
def request_for(scenario):
    c = generate_case(scenario).case
    return build_client_request(c, run_rules(c, demo_mode=True))


def test_client_request_lists_exactly_the_missing_documents():
    t = request_for("missing_month")
    assert "your payslip for July 2026" in t
    assert t.count("payslip for") == 1 and "bank statement for" not in t


def test_client_request_for_missing_statement():
    t = request_for("missing_statement")
    assert "your bank statement for August 2026" in t


def test_client_request_for_missing_letter():
    assert "letter from your employer" in request_for("missing_letter")


def test_client_request_for_a_late_set():
    t = request_for("wrong_period")
    assert "payslip for September 2026" in t and "bank statement for October 2026" in t


def test_client_request_is_empty_when_nothing_is_needed():
    assert request_for("good_a") == ""


@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_client_request_never_gives_advice(scenario):
    t = request_for(scenario)
    assert g.scan_text_for_banned(t) == []
    low = t.lower()
    for word in ("you should", "you must", "refus", "reject", "chance", "likely", "will succeed", "visa will"):
        assert word not in low
    if t:
        assert "not advice" in low and "reply" in low
