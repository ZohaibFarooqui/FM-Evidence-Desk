import json
from decimal import Decimal

import pytest

from fmdesk.models import Case
from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.synth.names import EMPLOYERS, SPONSORS
from fmdesk.synth.render import write_bundle

GOOD = [n for n in SCENARIOS if n.startswith("good_")]
DEFECTIVE = [n for n in SCENARIOS if not n.startswith("good_")]


def test_scenario_catalogue_covers_requested_defects():
    for name in ["missing_month", "below_threshold", "amount_mismatch", "wrong_period",
                 "missing_letter", "name_mismatch", "payslip_name_mismatch", "good_b"]:
        assert name in SCENARIOS


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_same_seed_gives_identical_truth_json(name):
    a = generate_case(name, seed=7).truth_json()
    b = generate_case(name, seed=7).truth_json()
    assert a == b


def test_different_seed_changes_the_case():
    assert generate_case("good_a", seed=1).truth_json() != generate_case("good_a", seed=2).truth_json()


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_truth_round_trips_to_a_case(name):
    truth = json.loads(generate_case(name, seed=3).truth_json())
    case = Case.model_validate(truth["case"])
    assert case.case_id == truth["case"]["case_id"]
    assert truth["expected_rule_outcomes"]
    assert set(truth) >= {"schema_version", "scenario", "seed", "planted_defects", "expected"}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_arithmetic_is_coherent(name):
    case = generate_case(name, seed=11).case
    for p in case.payslips:
        assert p.gross_pay - p.deductions == p.net_pay
    for s in case.statements:
        for prev, cur in zip(s.transactions, s.transactions[1:]):
            assert prev.balance + cur.amount == cur.balance
        assert all(t.balance >= 0 for t in s.transactions)


@pytest.mark.parametrize("name", GOOD)
def test_good_scenarios_plant_no_defects_and_have_matching_credits(name):
    b = generate_case(name, seed=5)
    assert b.planted_defects == []
    credits = {t.amount for s in b.case.statements for t in s.transactions if t.amount > 0}
    for p in b.case.payslips:
        assert p.net_pay in credits


@pytest.mark.parametrize("name", DEFECTIVE)
def test_defective_scenarios_list_planted_defects(name):
    assert generate_case(name, seed=5).planted_defects


def test_expected_outcomes_reflect_planted_defects():
    exp = generate_case("below_threshold", seed=1).expected_rule_outcomes
    assert exp["FMSE-THRESHOLD"] == "defect"
    exp = generate_case("missing_month", seed=1).expected_rule_outcomes
    assert exp["FMSE-2A"] == "defect" and exp["FMSE-CAT-A-FIGURE"] == "cannot_tell"
    exp = generate_case("good_a", seed=1).expected_rule_outcomes
    assert set(exp.values()) == {"pass"}


def test_missing_month_has_five_payslips_and_missing_letter_has_none():
    assert len(generate_case("missing_month", seed=1).case.payslips) == 5
    assert generate_case("missing_letter", seed=1).case.employer_letter is None


def test_only_fictional_identifiers_and_unallocated_sort_codes():
    for name in SCENARIOS:
        case = generate_case(name, seed=9).case
        assert case.sponsor_name in SPONSORS or name.endswith("mismatch") or name == "name_mismatch"
        for p in case.payslips:
            assert p.employer_name is None or p.employer_name in EMPLOYERS
        for s in case.statements:
            assert s.sort_code.startswith("00-00-")
            assert s.account_number.startswith("0000")


def test_pdfs_are_rendered_deterministically_with_synthetic_footer(tmp_path):
    bundle = generate_case("good_a", seed=4)
    d1, d2 = tmp_path / "one", tmp_path / "two"
    files1 = write_bundle(bundle, d1)
    files2 = write_bundle(bundle, d2)
    assert files1 and all(f.name.startswith("synth_") for f in files1)
    pdfs = [f for f in files1 if f.suffix == ".pdf"]
    assert len(pdfs) == 6 + 6 + 1  # payslips, statements, employer letter
    for f1 in files1:
        assert f1.read_bytes() == (d2 / f1.name).read_bytes()
    raw = (d1 / pdfs[0].name).read_bytes()
    assert raw.startswith(b"%PDF")
    # footer text is present in the (uncompressed) text of every pdf
    for f in pdfs:
        assert b"SYNTHETIC SAMPLE" in f.read_bytes()
    assert (d1 / "synth_good_a_truth.json").exists()


def test_amount_mismatch_credit_differs_from_payslip():
    b = generate_case("amount_mismatch", seed=2)
    credit_on = {t.date: t.amount for s in b.case.statements for t in s.transactions if t.amount > 0}
    diffs = [p.net_pay - credit_on[p.pay_date] for p in b.case.payslips]
    assert sorted(diffs) == [Decimal("0.00")] * 5 + [Decimal("150.00")]
