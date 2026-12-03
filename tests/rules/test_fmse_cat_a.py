from decimal import Decimal

from fmdesk.rules import cat_a_salaried as rule
from tests.rules.helpers import case_of, run


def test_counted_figure_is_gross_annual_salary_with_citation():
    r = run(rule, case_of())
    assert r.status == "pass" and r.counted_figure == Decimal("36000.00")
    assert "Category A" in r.citation and "lowest" in r.message


def test_lowest_gross_annual_salary_is_counted_after_a_salary_change():
    r = run(rule, case_of("good_a_salary_change"))
    assert r.counted_figure == Decimal("30000.00")


def test_cannot_tell_when_a_payslip_month_is_missing():
    r = run(rule, case_of("missing_month"))
    assert r.status == "cannot_tell" and r.counted_figure is None


def test_cannot_tell_when_no_payslips():
    case = case_of()
    case.payslips = []
    assert run(rule, case).status == "cannot_tell"


def test_defect_when_category_a_is_chosen_but_payslips_are_not_monthly_for_six_months():
    case = case_of("good_b")
    case.category = "A"
    # category A needs six months; three payslips supplied -> cannot fix a figure
    assert run(rule, case).status == "cannot_tell"


def test_figure_is_reproducible_byte_for_byte():
    a = run(rule, case_of()).model_dump_json()
    b = run(rule, case_of()).model_dump_json()
    assert a == b
