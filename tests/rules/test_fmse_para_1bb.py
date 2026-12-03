from fmdesk.rules import para_1bb_payslip_form as rule
from tests.rules.helpers import case_of, run


def test_pass_when_every_payslip_shows_employer():
    r = run(rule, case_of())
    assert r.status == "pass" and "1(bb)" in r.citation


def test_defect_when_a_payslip_shows_no_employer_and_no_authenticity_letter():
    r = run(rule, case_of("no_employer_on_payslip"))
    assert r.status == "defect"
    assert len(r.input_refs) == 1 and r.input_refs[0].endswith("#employer_name")


def test_pass_when_authenticity_letter_covers_missing_employer_name():
    case = case_of("no_employer_on_payslip")
    case.authenticity_letter_doc = "synth_authenticity_letter"
    r = run(rule, case)
    assert r.status == "pass" and "authenticity letter" in r.message


def test_cannot_tell_when_there_are_no_payslips():
    case = case_of()
    case.payslips = []
    assert run(rule, case).status == "cannot_tell"
