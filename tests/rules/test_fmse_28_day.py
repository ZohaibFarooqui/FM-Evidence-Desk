from datetime import date, timedelta

from fmdesk.models import Case, Payslip, BankStatement
from fmdesk.rules import para_28_day_currency as rule
from tests.rules.helpers import case_of, run, with_app_date


def minimal(pay: date, stmt_end: date, app: date) -> Case:
    base = case_of()
    p = base.payslips[0].model_copy(update={"pay_date": pay})
    s = base.statements[0].model_copy(update={"period_end": stmt_end})
    return base.model_copy(update={"payslips": [p], "statements": [s], "application_date": app})


def test_pass_for_recent_evidence():
    r = run(rule, case_of())
    assert r.status == "pass" and "1(l)" in r.citation


def test_day_28_passes_and_day_29_is_a_defect():
    pay = date(2026, 10, 30)
    assert run(rule, minimal(pay, pay, pay + timedelta(days=28))).status == "pass"
    r = run(rule, minimal(pay, pay, pay + timedelta(days=29)))
    assert r.status == "defect" and "29" in r.message


def test_month_end_boundary():
    assert run(rule, minimal(date(2026, 1, 31), date(2026, 1, 31), date(2026, 2, 28))).status == "pass"
    assert run(rule, minimal(date(2026, 1, 31), date(2026, 1, 31), date(2026, 3, 1))).status == "defect"


def test_leap_day_boundary():
    assert run(rule, minimal(date(2028, 2, 1), date(2028, 2, 1), date(2028, 2, 29))).status == "pass"
    assert run(rule, minimal(date(2028, 2, 1), date(2028, 2, 1), date(2028, 3, 1))).status == "defect"


def test_stale_statement_alone_is_a_defect():
    app = date(2026, 11, 20)
    r = run(rule, minimal(date(2026, 11, 10), date(2026, 10, 1), app))
    assert r.status == "defect" and any("statement" in i for i in r.items)


def test_wrong_period_scenario_is_a_defect():
    assert run(rule, case_of("wrong_period")).status == "defect"


def test_evidence_dated_after_application_is_cannot_tell():
    pay = date(2026, 10, 30)
    assert run(rule, minimal(pay, pay, pay - timedelta(days=1))).status == "cannot_tell"


def test_cannot_tell_when_nothing_supplied():
    case = case_of()
    case.payslips, case.statements = [], []
    assert run(rule, case).status == "cannot_tell"
