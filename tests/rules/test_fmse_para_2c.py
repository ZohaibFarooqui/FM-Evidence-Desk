from datetime import timedelta

from fmdesk.rules import para_2c_bank_statements as rule
from tests.rules.helpers import case_of, run


def test_pass_when_every_payslip_has_a_matching_credit():
    r = run(rule, case_of())
    assert r.status == "pass" and "2(c)" in r.citation
    assert len(r.input_refs) >= 12  # payslip net and bank line for each month


def test_defect_on_amount_mismatch():
    r = run(rule, case_of("amount_mismatch"))
    assert r.status == "defect" and any("150.00" in i for i in r.items)


def test_defect_on_third_party_account():
    assert run(rule, case_of("name_mismatch")).status == "defect"


def test_defect_when_statement_missing():
    assert run(rule, case_of("missing_statement")).status == "defect"


def test_cannot_tell_when_ambiguous():
    case = case_of()
    stmt = case.statements[0]
    credit = next(t for t in stmt.transactions if t.amount > 0)
    dup = credit.model_copy(update={"line": 99, "date": credit.date - timedelta(days=1)})
    stmt.transactions = [*stmt.transactions, dup]
    assert run(rule, case).status == "cannot_tell"


def test_cannot_tell_when_no_payslips():
    case = case_of()
    case.payslips = []
    assert run(rule, case).status == "cannot_tell"
