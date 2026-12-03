from datetime import timedelta
from decimal import Decimal

import pytest

from fmdesk.models import Transaction
from fmdesk.reconcile.matching import Status, reconcile
from fmdesk.synth import SCENARIOS, generate_case


def case_of(name="good_a", seed=1):
    return generate_case(name, seed).case


def status_by_month(case, result):
    return {m.payslip_id: m for m in result.matches}


def salary_credit(case, idx):
    stmt = case.statements[idx]
    return stmt, next(t for t in stmt.transactions if t.amount > 0)


def edit_credit(case, idx, **changes):
    stmt, credit = salary_credit(case, idx)
    new = credit.model_copy(update=changes)
    stmt.transactions = [new if t.line == credit.line else t for t in stmt.transactions]
    return credit


def test_exact_match_for_every_payslip_with_provenance():
    case = case_of()
    res = reconcile(case)
    assert [m.status for m in res.matches] == [Status.MATCHED] * 6
    m = res.matches[0]
    assert m.credits[0].provenance.document_id == case.statements[0].doc_id
    assert m.credits[0].provenance.location.startswith("line ")
    assert m.payslip_net_provenance.location == "net_pay"


def test_date_window_edge():
    case = case_of()
    pay = case.payslips[0].pay_date
    edit_credit(case, 0, date=pay + timedelta(days=3))
    assert reconcile(case).matches[0].status == Status.MATCHED
    edit_credit(case, 0, date=pay + timedelta(days=4))
    m = reconcile(case).matches[0]
    assert m.status == Status.UNMATCHED and m.reason_code == "no_credit_in_window"


def test_one_penny_tolerance_edge():
    case = case_of()
    net = case.payslips[0].net_pay
    edit_credit(case, 0, amount=net - Decimal("0.01"))
    assert reconcile(case).matches[0].status == Status.MATCHED
    edit_credit(case, 0, amount=net - Decimal("0.02"))
    m = reconcile(case).matches[0]
    assert m.status == Status.UNMATCHED and m.reason_code == "amount_differs"
    assert m.difference == Decimal("0.02")


def test_amount_mismatch_scenario_reports_difference():
    case = case_of("amount_mismatch")
    res = reconcile(case)
    bad = [m for m in res.matches if m.status != Status.MATCHED]
    assert len(bad) == 1 and bad[0].difference == Decimal("150.00")


def test_truncated_payer_name_still_matches():
    res = reconcile(case_of("good_a_truncated_payer"))
    assert all(m.status == Status.MATCHED for m in res.matches)


def test_joint_account_is_accepted():
    res = reconcile(case_of("good_a_joint"))
    assert all(m.status == Status.MATCHED for m in res.matches)


def test_third_party_account_is_not_matched():
    res = reconcile(case_of("name_mismatch"))
    assert {m.status for m in res.matches} == {Status.UNMATCHED}
    assert {m.reason_code for m in res.matches} == {"account_not_in_sponsor_name"}


def test_missing_statement_month_is_unmatched():
    res = reconcile(case_of("missing_statement"))
    bad = [m for m in res.matches if m.status != Status.MATCHED]
    assert [m.reason_code for m in bad] == ["no_statement_for_date"]


def test_missing_payslip_month_is_not_invented():
    res = reconcile(case_of("missing_month"))
    assert len(res.matches) == 5 and all(m.status == Status.MATCHED for m in res.matches)


def test_duplicate_credit_in_window_is_ambiguous_never_resolved():
    case = case_of()
    stmt, credit = salary_credit(case, 0)
    dup = credit.model_copy(update={"line": 99, "date": credit.date - timedelta(days=1)})
    stmt.transactions = [*stmt.transactions, dup]
    m = reconcile(case).matches[0]
    assert m.status == Status.AMBIGUOUS and len(m.credits) == 2
    assert m.reason_code == "several_candidate_credits"


def test_one_deposit_matching_two_payslips_is_ambiguous():
    case = case_of()
    twin = case.payslips[0].model_copy(update={
        "doc_id": case.payslips[0].doc_id + "_copy",
        "pay_date": case.payslips[0].pay_date - timedelta(days=2)})
    case.payslips = [case.payslips[0], twin, *case.payslips[1:]]
    res = reconcile(case)
    assert res.matches[0].status == Status.AMBIGUOUS
    assert res.matches[1].status == Status.AMBIGUOUS
    assert res.matches[1].reason_code == "credit_matches_several_payslips"


def test_weekend_payroll_credited_on_friday():
    case = case_of()
    p = case.payslips[0]
    saturday = p.pay_date + timedelta(days=(5 - p.pay_date.weekday()) % 7 or 7)
    case.payslips[0] = p.model_copy(update={"pay_date": saturday})
    edit_credit(case, 0, date=saturday - timedelta(days=1))
    # keep the pay date inside the statement period
    case.statements[0].period_end = saturday + timedelta(days=2)
    assert reconcile(case).matches[0].status == Status.MATCHED


def test_net_pay_split_across_two_credits_matches_and_is_flagged():
    case = case_of()
    stmt, credit = salary_credit(case, 0)
    half = (credit.amount / 2).quantize(Decimal("0.01"))
    first = credit.model_copy(update={"amount": half})
    second = credit.model_copy(update={"line": 98, "amount": credit.amount - half})
    stmt.transactions = [first if t.line == credit.line else t for t in stmt.transactions] + [second]
    m = reconcile(case).matches[0]
    assert m.status == Status.MATCHED and m.split and len(m.credits) == 2


def test_unrelated_payer_is_not_matched():
    case = case_of()
    edit_credit(case, 0, description="BGC SOMEONE ELSE LTD")
    m = reconcile(case).matches[0]
    assert m.status == Status.UNMATCHED


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_reconciliation_reproduces_planted_truth(name):
    b = generate_case(name, seed=20261203)
    res = reconcile(b.case)
    got = {m.payslip_id: m.status.value for m in res.matches}
    assert got == b.expected["reconciliation"]
