from pathlib import Path

from tests import guardrails as g


def test_no_env_file_or_real_document_is_tracked():
    assert g.bad_tracked(g.tracked_files()) == []


def test_tracked_file_checker_detects_violations():
    assert g.bad_tracked([".env", "docs/a.pdf", "x/payslip.PNG"]) == [".env", "docs/a.pdf", "x/payslip.PNG"]
    assert g.bad_tracked([".env.example", "data/synthetic/synth_x.pdf", "a.py"]) == []


def test_banned_phrase_scanner_catches_a_planted_violation():
    assert g.scan_text_for_banned("The requirement met in full.") == ["requirement met"]
    assert "eligible" in g.scan_text_for_banned("Applicant is ELIGIBLE")
    assert g.scan_text_for_banned("evidence present; adviser to review") == []


def test_banned_phrases_absent_from_product_code_and_rules():
    hits = g.scan_tree_for_banned([g.ROOT / "fmdesk", g.ROOT / "rules"])
    assert hits == []


def test_rules_and_reconcile_import_no_llm_client_or_extraction():
    assert g.llm_imports_in(g.ROOT / "fmdesk" / "rules") == []
    assert g.llm_imports_in(g.ROOT / "fmdesk" / "reconcile") == []


def test_import_scanner_detects_planted_llm_import(tmp_path: Path):
    f = tmp_path / "bad.py"
    f.write_text("import anthropic\nfrom fmdesk.extraction import x\n")
    mods = g.imported_modules(f.read_text())
    assert "anthropic" in mods and "fmdesk.extraction" in mods
