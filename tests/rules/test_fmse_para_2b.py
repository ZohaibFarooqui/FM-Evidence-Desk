from decimal import Decimal

from fmdesk.rules import para_2b_employer_letter as rule
from tests.rules.helpers import case_of, run


def test_pass_when_letter_complete_and_consistent():
    r = run(rule, case_of())
    assert r.status == "pass" and "2(b)" in r.citation


def test_defect_when_letter_missing():
    r = run(rule, case_of("missing_letter"))
    assert r.status == "defect" and "no employer letter" in r.message


def test_defect_when_letter_unsigned():
    case = case_of()
    case.employer_letter.signed = False
    assert run(rule, case).status == "defect"


def test_defect_when_letter_salary_differs_from_latest_payslip():
    case = case_of()
    case.employer_letter.gross_annual_salary = Decimal("40000.00")
    r = run(rule, case)
    assert r.status == "defect" and any("salary" in i for i in r.items)


def test_defect_when_letter_names_a_different_employee_or_employer():
    case = case_of()
    case.employer_letter.employee_name = "Brooke Samplestone"
    assert run(rule, case).status == "defect"
    case = case_of()
    case.employer_letter.employer_name = "Unrelated Holdings Ltd"
    assert run(rule, case).status == "defect"


def test_letter_without_payslips_cannot_be_compared():
    case = case_of()
    case.payslips = []
    assert run(rule, case).status == "cannot_tell"


def test_salary_change_scenario_passes():
    assert run(rule, case_of("good_a_salary_change")).status == "pass"
