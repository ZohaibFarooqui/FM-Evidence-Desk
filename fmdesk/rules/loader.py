from __future__ import annotations

from pathlib import Path

import yaml

from fmdesk.rules.base import RuleMeta, RuleSet, Threshold

RULES_ROOT = Path(__file__).resolve().parents[2] / "rules"
DEFAULT_VERSION = "2026-04-11"


def load_ruleset(version: str = DEFAULT_VERSION, root: Path = RULES_ROOT) -> RuleSet:
    folder = root / version
    rules = yaml.safe_load((folder / "rules.yaml").read_text(encoding="utf-8"))
    thr = yaml.safe_load((folder / "thresholds.yaml").read_text(encoding="utf-8"))
    return RuleSet(
        version=str(rules["ruleset_version"]),
        effective_from=rules["effective_from"],
        rules={r["id"]: RuleMeta(**r) for r in rules["rules"]},
        thresholds=[Threshold(**t) for t in thr["thresholds"]],
        default_cohort=thr["default_cohort"],
    )
