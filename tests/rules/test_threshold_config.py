from datetime import date
from decimal import Decimal

from fmdesk.rules import cat_a_salaried, threshold
from fmdesk.rules.loader import load_ruleset
from tests.rules.helpers import case_of, run


def figure(case):
    return {"FMSE-CAT-A-FIGURE": run(cat_a_salaried, case)}


def test_threshold_comes_from_dated_data_with_source():
    rs = load_ruleset()
    t = rs.threshold_for(date(2026, 11, 15), None)
    assert t.amount == Decimal("29000") and "guidance" in t.source.lower()


def test_figure_at_or_above_configured_threshold_is_reported_plainly():
    case = case_of()
    r = run(threshold, case, figure(case))
    assert r.status == "pass" and "adviser" in r.message


def test_defect_when_figure_below_configured_threshold():
    case = case_of("below_threshold")
    r = run(threshold, case, figure(case))
    assert r.status == "defect" and "24,000.00" in r.message and "29,000" in r.message


def test_exactly_at_threshold_is_not_below():
    case = case_of()
    f = figure(case)
    f["FMSE-CAT-A-FIGURE"] = f["FMSE-CAT-A-FIGURE"].model_copy(update={"counted_figure": Decimal("29000.00")})
    assert run(threshold, case, f).status == "pass"
    f["FMSE-CAT-A-FIGURE"] = f["FMSE-CAT-A-FIGURE"].model_copy(update={"counted_figure": Decimal("28999.99")})
    assert run(threshold, case, f).status == "defect"


def test_cannot_tell_when_figure_not_fixed():
    case = case_of("missing_month")
    assert run(threshold, case, figure(case)).status == "cannot_tell"


def test_earlier_cohort_threshold_is_selected_by_case_cohort():
    rs = load_ruleset()
    assert rs.threshold_for(date(2026, 11, 15), "pre_2024_04_11").amount == Decimal("18600")
    case = case_of("below_threshold").model_copy(update={"threshold_cohort": "pre_2024_04_11"})
    r = run(threshold, case, figure(case))
    assert r.status == "pass"  # 24,000 is above the earlier cohort's 18,600


def test_category_b_figure_is_used_when_category_is_b():
    case = case_of("good_b")
    f = {"FMSE-CAT-B-FIGURE": run(__import__("fmdesk.rules.cat_b_short_service", fromlist=["x"]), case)}
    assert run(threshold, case, f).status == "pass"
