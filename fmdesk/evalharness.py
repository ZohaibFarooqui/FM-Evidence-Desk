"""P7: evaluation harness. Runs every synthetic scenario through extraction + rules and compares
with the planted defects. Thresholds are the gate-3 figures in docs/gates.md; never loosen them."""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from fmdesk.extraction.accuracy import Score, score_case
from fmdesk.extraction.registry import get_provider
from fmdesk.extraction.types import ExtractionProvider
from fmdesk.pipeline import run_folder
from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.synth.render import write_bundle

FIELD_THRESHOLD = 0.98  # gates.md gate 3: 98% key fields
GAP_THRESHOLD = 0.90  # gates.md gate 3: 90% gap agreement
KILL_THRESHOLD = 0.95  # chapter 16 P7: kill line for field accuracy
DEFAULT_SEED = 20261203
SEVERITY = {"pass": 0, "cannot_tell": 1, "defect": 2}


@dataclass
class ScenarioEval:
    scenario: str
    field_score: Score
    agree: int
    total: int
    disagreements: list[str]
    false_pass: int
    false_defect: int
    errors: list[str] = field(default_factory=list)

    @property
    def wrong_fields(self) -> list[str]:
        return self.field_score.wrong


@dataclass
class EvalReport:
    provider: str
    scenarios: list[ScenarioEval]
    expected: list[str]
    got: list[str]

    @property
    def field_accuracy(self) -> float:
        c = sum(s.field_score.correct for s in self.scenarios)
        t = sum(s.field_score.total for s in self.scenarios)
        return c / t if t else 0.0

    @property
    def gap_agreement(self) -> float:
        t = sum(s.total for s in self.scenarios)
        return sum(s.agree for s in self.scenarios) / t if t else 0.0

    @property
    def kappa(self) -> float:
        return cohens_kappa(self.expected, self.got)

    @property
    def false_pass_rate(self) -> float:
        """Share of expected defect/cannot_tell outcomes that the run reported as pass."""
        n = sum(1 for e in self.expected if e != "pass")
        return sum(s.false_pass for s in self.scenarios) / n if n else 0.0

    @property
    def false_defect_rate(self) -> float:
        n = sum(1 for e in self.expected if e == "pass")
        return sum(s.false_defect for s in self.scenarios) / n if n else 0.0

    @property
    def passed(self) -> bool:
        return self.field_accuracy >= FIELD_THRESHOLD and self.gap_agreement >= GAP_THRESHOLD

    def by_doc_type(self) -> dict[str, tuple[int, int]]:
        agg: dict[str, list[int]] = {}
        for s in self.scenarios:
            for k, (c, t) in s.field_score.by_type.items():
                a = agg.setdefault(k, [0, 0])
                a[0] += c
                a[1] += t
        return {k: (v[0], v[1]) for k, v in agg.items()}


def cohens_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(x == y for x, y in zip(a, b)) / n
    labels = set(a) | set(b)
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in labels)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def run_eval(provider: str | ExtractionProvider = "text", seed: int = DEFAULT_SEED,
             scenarios: list[str] | None = None) -> EvalReport:
    prov = get_provider(provider) if isinstance(provider, str) else provider
    evals: list[ScenarioEval] = []
    exp_all: list[str] = []
    got_all: list[str] = []
    with tempfile.TemporaryDirectory(prefix="fmdesk_eval_") as tmp:
        for name in scenarios or list(SCENARIOS):
            bundle = generate_case(name, seed)
            folder = Path(tmp) / name
            write_bundle(bundle, folder)
            run = run_folder(folder, prov)
            fs = score_case(run.case, bundle.case)
            got = {r.rule_id: r.status.value for r in run.results}
            agree = fp = fd = 0
            bad: list[str] = []
            for rule, exp in bundle.expected_rule_outcomes.items():
                g = got.get(rule, "missing")
                exp_all.append(exp)
                got_all.append(g)
                if g == exp:
                    agree += 1
                else:
                    bad.append(f"{rule}: expected {exp}, got {g}")
                    fp += exp != "pass" and g == "pass"
                    fd += exp == "pass" and g != "pass"
            evals.append(ScenarioEval(name, fs, agree, len(bundle.expected_rule_outcomes), bad, fp, fd,
                                      run.extraction.errors))
    return EvalReport(getattr(prov, "name", "?"), evals, exp_all, got_all)


def format_report(rep: EvalReport) -> str:
    pct = lambda x: f"{x * 100:.1f}%"  # noqa: E731
    out = ["FM EVIDENCE DESK - EVALUATION (synthetic scenarios, demo mode, rules unreviewed)",
           f"Extraction provider: {rep.provider}. NOTE: synthetic accuracy overstates real accuracy; these",
           "documents are clean, generated and rule-friendly. Gate 3 needs 50+ consented real bundles.", "",
           f"{'scenario':<26}{'fields':>9}{'rules agree':>14}  notes", "-" * 70]
    for s in rep.scenarios:
        note = "; ".join(s.disagreements + s.errors)[:60]
        out.append(f"{s.scenario:<26}{pct(s.field_score.accuracy):>9}{f'{s.agree}/{s.total}':>14}  {note}")
    out += ["", "By document type (fields correct / total):"]
    for k, (c, t) in sorted(rep.by_doc_type().items()):
        out.append(f"  {k:<18}{c}/{t}  {pct(c / t)}")
    ok_f = rep.field_accuracy >= FIELD_THRESHOLD
    ok_g = rep.gap_agreement >= GAP_THRESHOLD
    out += ["",
            f"Key-field accuracy : {pct(rep.field_accuracy):>7}   threshold >= 98%  (kill line 95%)  "
            f"{'PASS' if ok_f else 'BELOW THRESHOLD' if rep.field_accuracy >= KILL_THRESHOLD else 'BELOW KILL LINE'}",
            f"Gap agreement      : {pct(rep.gap_agreement):>7}   threshold >= 90%  "
            f"{'PASS' if ok_g else 'BELOW THRESHOLD'}",
            f"Cohen's kappa (rule outcomes): {rep.kappa:.3f}",
            f"False-pass rate (planted defect reported as pass): {pct(rep.false_pass_rate)}",
            f"False-defect rate (clean item reported as defect/cannot-tell): {pct(rep.false_defect_rate)}",
            "", "OVERALL: " + ("PASS" if rep.passed else "FAIL")]
    return "\n".join(out)
