from fmdesk.rules import gross_vs_net as rule
from tests.rules.helpers import case_of, run


def test_pass_when_statements_show_full_net_amount():
    r = run(rule, case_of())
    assert r.status == "pass" and "1(n)" in r.citation
    assert "solicitor to verify" in r.verify_note.lower()


def test_defect_net_only_when_credit_is_short():
    r = run(rule, case_of("amount_mismatch"))
    assert r.status == "defect" and any("net" in i for i in r.items)


def test_defect_when_no_statement_shows_the_net_pay():
    assert run(rule, case_of("name_mismatch")).status == "defect"


def test_cannot_tell_when_ambiguous():
    from datetime import timedelta
    case = case_of()
    stmt = case.statements[0]
    credit = next(t for t in stmt.transactions if t.amount > 0)
    stmt.transactions = [*stmt.transactions,
                         credit.model_copy(update={"line": 99, "date": credit.date - timedelta(days=1)})]
    assert run(rule, case).status == "cannot_tell"


def test_cannot_tell_without_payslips():
    case = case_of()
    case.payslips = []
    assert run(rule, case).status == "cannot_tell"
