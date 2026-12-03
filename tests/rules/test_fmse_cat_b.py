from datetime import date
from decimal import Decimal

from fmdesk.rules import cat_b_short_service as rule
from tests.rules.helpers import case_of, run


def test_counted_figure_is_salary_at_application_date_from_latest_payslip():
    r = run(rule, case_of("good_b"))
    assert r.status == "pass" and r.counted_figure == Decimal("36000.00")
    assert "Category B" in r.citation


def test_cannot_tell_when_start_date_unknown():
    case = case_of("good_b")
    case.employer_letter = None
    assert run(rule, case).status == "cannot_tell"


def test_cannot_tell_when_a_payslip_is_missing():
    case = case_of("good_b")
    case.payslips = case.payslips[1:]
    assert run(rule, case).status == "cannot_tell"


def test_defect_when_six_months_or_more_with_employer():
    case = case_of("good_b")
    case.employer_letter.employment_start = date(2026, 5, 1)  # six full months to Nov 2026
    r = run(rule, case)
    assert r.status == "defect" and "six months" in r.message


def test_not_applicable_message_when_category_a():
    r = run(rule, case_of())
    assert r.status == "cannot_tell" and "category" in r.message.lower()
