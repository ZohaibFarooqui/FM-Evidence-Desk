from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from fmdesk.report import case_report
from fmdesk.rules.engine import run_rules
from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.synth.render import write_bundle

DEFAULT_SEED = 20261203
DEFAULT_DEMO = ["good_a", "missing_month", "amount_mismatch", "below_threshold", "good_b"]
DEFAULT_OUT = Path("data") / "synthetic"


def _scenarios(args: argparse.Namespace) -> list[str] | None:
    if getattr(args, "all", False):
        return list(SCENARIOS)
    names = args.scenario or None
    for n in names or []:
        if n not in SCENARIOS:
            print(f"unknown scenario '{n}'. Available: {', '.join(SCENARIOS)}", file=sys.stderr)
            return None
    return names


def cmd_demo(args: argparse.Namespace) -> int:
    names = _scenarios(args)
    if args.scenario and names is None:
        return 2
    names = names or DEFAULT_DEMO
    print("FM EVIDENCE DESK - demo (synthetic data, rules unreviewed, demo mode)\n")
    for name in names:
        bundle = generate_case(name, args.seed)
        if args.render:
            write_bundle(bundle, Path(args.out) / name)
        results = run_rules(bundle.case, demo_mode=True)
        print(case_report(bundle.case, results, scenario=name, truth=bundle))
    if args.render:
        print(f"PDFs and truth files written under {args.out}")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    names = _scenarios(args)
    if args.scenario and names is None:
        return 2
    names = names or list(SCENARIOS)
    out = Path(args.out)
    files: dict[str, str] = {}
    for name in names:
        for f in write_bundle(generate_case(name, args.seed), out / name):
            files[f"{name}/{f.name}"] = hashlib.sha256(f.read_bytes()).hexdigest()
    manifest = {"synthetic": True, "seed": args.seed, "files": dict(sorted(files.items()))}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(f"wrote {len(files)} synthetic files for {len(names)} scenario(s) to {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="fmdesk", description="FM Evidence Desk (synthetic data only)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="generate synthetic cases, run rules and print the adviser report")
    d.add_argument("--scenario", action="append", help="scenario name (repeatable)")
    d.add_argument("--all", action="store_true", help="run every scenario")
    d.add_argument("--seed", type=int, default=DEFAULT_SEED)
    d.add_argument("--render", action="store_true", help="also write PDFs and truth files")
    d.add_argument("--out", default=str(DEFAULT_OUT))
    d.set_defaults(func=cmd_demo)
    g = sub.add_parser("generate", help="write synthetic PDFs, truth JSON and a manifest")
    g.add_argument("--scenario", action="append")
    g.add_argument("--seed", type=int, default=DEFAULT_SEED)
    g.add_argument("--out", default=str(DEFAULT_OUT))
    g.set_defaults(func=cmd_generate)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
