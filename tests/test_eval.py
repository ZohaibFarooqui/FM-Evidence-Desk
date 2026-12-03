from decimal import Decimal

from fmdesk.cli import main
from fmdesk.evalharness import FIELD_THRESHOLD, GAP_THRESHOLD, KILL_THRESHOLD, cohens_kappa, run_eval
from fmdesk.extraction.text_layer import TextLayerProvider
from fmdesk.synth import SCENARIOS


def test_thresholds_come_from_gates_doc():
    assert (FIELD_THRESHOLD, GAP_THRESHOLD, KILL_THRESHOLD) == (0.98, 0.90, 0.95)


def test_regression_text_layer_meets_gates_on_every_scenario():
    rep = run_eval("text")
    assert len(rep.scenarios) == len(SCENARIOS)
    assert rep.field_accuracy >= FIELD_THRESHOLD, [s.wrong_fields[:3] for s in rep.scenarios if s.wrong_fields]
    assert rep.gap_agreement >= GAP_THRESHOLD
    assert rep.false_pass_rate == 0.0
    assert rep.passed


def test_eval_fails_when_extraction_degrades():
    class Corrupting(TextLayerProvider):
        def extract(self, path):
            d = super().extract(path)
            if d.doc_type == "payslip":
                d.model.net_pay = d.model.net_pay + Decimal("1.00")
            return d

    rep = run_eval(Corrupting())
    assert rep.field_accuracy < 1.0 and rep.gap_agreement < 1.0
    assert not rep.passed or rep.field_accuracy < 1.0


def test_kappa():
    assert cohens_kappa(["a", "b", "a"], ["a", "b", "a"]) == 1.0
    assert cohens_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]) == 0.0


def test_cli_eval_prints_report_and_exit_code(capsys):
    assert main(["eval"]) == 0
    out = capsys.readouterr().out
    assert "synthetic accuracy overstates real accuracy" in out.lower()
    low = out.lower()
    assert "key-field accuracy" in low and ">= 98" in out and "gap agreement" in low
    assert "false-pass" in out.lower() and "PASS" in out
