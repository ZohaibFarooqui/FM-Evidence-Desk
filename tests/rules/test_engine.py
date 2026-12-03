import pytest

from fmdesk.rules.engine import UnreviewedRuleSetError, run_rules
from fmdesk.rules.loader import load_ruleset
from fmdesk.synth import SCENARIOS, generate_case


def test_unreviewed_ruleset_refuses_to_run_outside_demo_mode():
    case = generate_case("good_a", 1).case
    with pytest.raises(UnreviewedRuleSetError):
        run_rules(case)


def test_every_rule_is_unreviewed_and_marked_for_solicitor_verification():
    rs = load_ruleset()
    assert rs.rules and all(r.review_status == "unreviewed" for r in rs.rules.values())
    assert all("solicitor to verify" in r.verify_note.lower() for r in rs.rules.values())


def test_results_are_reproducible_byte_for_byte():
    case = generate_case("missing_month", 1).case
    a = [r.model_dump_json() for r in run_rules(case, demo_mode=True)]
    b = [r.model_dump_json() for r in run_rules(case, demo_mode=True)]
    assert a == b


def test_every_result_cites_a_rule_and_the_ruleset_version():
    for r in run_rules(generate_case("good_a", 1).case, demo_mode=True):
        assert r.rule_id and r.citation and r.ruleset_version == "2026-04-11"
        assert r.status in {"pass", "defect", "cannot_tell", "out_of_scope"}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_engine_reproduces_planted_truth(name):
    b = generate_case(name, seed=20261203)
    got = {r.rule_id: r.status.value for r in run_rules(b.case, demo_mode=True)}
    assert got == b.expected_rule_outcomes


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_counted_figure_matches_truth(name):
    b = generate_case(name, seed=20261203)
    figs = [r.counted_figure for r in run_rules(b.case, demo_mode=True) if "FIGURE" in r.rule_id]
    exp = b.expected["counted_figure"]
    assert (str(figs[0]) if figs[0] is not None else None) == exp
