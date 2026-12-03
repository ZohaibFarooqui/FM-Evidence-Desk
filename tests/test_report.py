import json

from fmdesk.report import build_gaps, case_report, facts_for
from fmdesk.rules.engine import run_rules
from fmdesk.synth import generate_case
from tests import guardrails as g


def report_for(name):
    b = generate_case(name, 20261203)
    return b, case_report(b.case, run_rules(b.case, demo_mode=True), scenario=name, truth=b)


def test_facts_carry_document_page_and_location():
    case = generate_case("good_a", 1).case
    facts = facts_for(case)
    net = [f for f in facts if f.label == "net pay"]
    assert len(net) == 6
    assert all(f.provenance.document_id.startswith("synth_") and f.provenance.location == "net_pay"
               for f in net)
    assert any(f.label == "bank credit matched to net pay" for f in facts)


def test_good_case_has_no_gaps():
    b = generate_case("good_a", 1)
    assert build_gaps(run_rules(b.case, demo_mode=True)) == []


def test_missing_month_gap_is_classified_missing_and_cites_rule():
    b = generate_case("missing_month", 1)
    gaps = build_gaps(run_rules(b.case, demo_mode=True))
    miss = [x for x in gaps if x.kind == "missing"]
    assert miss and miss[0].rule_id == "FMSE-2A" and "2(a)" in miss[0].citation
    assert any(x.kind == "cannot_tell" for x in gaps)


def test_amount_mismatch_gap_is_classified_inconsistent():
    b = generate_case("amount_mismatch", 1)
    gaps = build_gaps(run_rules(b.case, demo_mode=True))
    assert any(x.kind == "inconsistent" and x.rule_id == "FMSE-2C" for x in gaps)


def test_report_sections_and_disclaimer():
    _, text = report_for("missing_month")
    for heading in ["FACTS AND SOURCES", "RULE FINDINGS", "GAP LIST", "NOTES FOR THE ADVISER"]:
        assert heading in text
    assert "no advice" in text.lower() and "synthetic" in text.lower()
    assert "solicitor to verify" in text.lower()
    assert "FMSE-2A" in text and "para 2(a)" in text
    assert "Ground truth" in text and "agree" in text


def test_report_never_uses_banned_phrases_for_any_scenario():
    from fmdesk.synth import SCENARIOS
    for name in SCENARIOS:
        _, text = report_for(name)
        assert g.scan_text_for_banned(text) == [], name
