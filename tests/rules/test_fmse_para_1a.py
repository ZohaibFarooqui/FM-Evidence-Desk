from fmdesk.rules import para_1a_bank_statement_form as rule
from tests.rules.helpers import case_of, run


def test_pass_when_statements_in_sponsor_name_cover_required_months():
    r = run(rule, case_of())
    assert r.status == "pass" and r.rule_id == "FMSE-1A"
    assert "1(a)" in r.citation


def test_pass_for_joint_account():
    assert run(rule, case_of("good_a_joint")).status == "pass"


def test_defect_when_account_holder_is_not_the_sponsor():
    r = run(rule, case_of("name_mismatch"))
    assert r.status == "defect"
    assert any("holder" in i for i in r.items)


def test_defect_when_no_authenticity_evidence():
    case = case_of()
    case.statements[2].authenticity_evidence = False
    r = run(rule, case)
    assert r.status == "defect" and any("authenticity" in i for i in r.items)


def test_defect_when_a_required_month_has_no_statement():
    r = run(rule, case_of("missing_statement"))
    assert r.status == "defect" and any("no statement covers" in i for i in r.items)


def test_defect_when_statements_cover_the_wrong_period():
    assert run(rule, case_of("wrong_period")).status == "defect"


def test_defect_when_no_statements_supplied():
    case = case_of()
    case.statements = []
    r = run(rule, case)
    assert r.status == "defect"


def test_cannot_tell_when_category_b_start_date_is_unknown():
    case = case_of("good_b")
    case.employer_letter = None
    assert run(rule, case).status == "cannot_tell"
