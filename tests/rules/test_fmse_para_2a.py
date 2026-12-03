from fmdesk.rules import para_2a_payslips as rule
from tests.rules.helpers import case_of, run


def test_pass_with_six_consecutive_monthly_payslips():
    r = run(rule, case_of())
    assert r.status == "pass" and "2(a)" in r.citation and len(r.input_refs) == 6


def test_defect_names_the_missing_month():
    r = run(rule, case_of("missing_month"))
    assert r.status == "defect" and any("missing" in i for i in r.items)


def test_defect_when_payslips_are_for_the_wrong_period():
    r = run(rule, case_of("wrong_period"))
    assert r.status == "defect" and len([i for i in r.items if "missing" in i]) == 2


def test_defect_when_payslip_is_in_a_different_name():
    r = run(rule, case_of("payslip_name_mismatch"))
    assert r.status == "defect" and any("name" in i for i in r.items)


def test_category_b_requires_only_months_since_start():
    assert run(rule, case_of("good_b")).status == "pass"
    case = case_of("good_b")
    case.payslips = case.payslips[:2]
    assert run(rule, case).status == "defect"


def test_cannot_tell_for_category_b_without_start_date():
    case = case_of("good_b")
    case.employer_letter = None
    assert run(rule, case).status == "cannot_tell"
