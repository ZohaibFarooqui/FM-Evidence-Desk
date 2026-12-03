from fmdesk.rules import out_of_scope
from tests.rules.helpers import case_of, run


def test_no_categories_no_results():
    assert out_of_scope.check_all(case_of(), None) == []


def test_each_declared_category_gets_an_explicit_out_of_scope_result():
    case = case_of().model_copy(update={"other_income_categories": ["C", "F", "G"]})
    results = out_of_scope.check_all(case, __import__("fmdesk.rules.engine", fromlist=["x"]).build_context(case))
    assert [r.status for r in results] == ["out_of_scope"] * 3
    assert [r.rule_id for r in results] == ["FMSE-OOS-C", "FMSE-OOS-F", "FMSE-OOS-G"]
    assert all("not covered" in r.message for r in results)
