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


def cmd_extract(args: argparse.Namespace) -> int:
    from fmdesk.extraction import ExtractionError, extract_folder
    from fmdesk.extraction.accuracy import score_case
    from fmdesk.extraction.fake import load_truth_case
    from fmdesk.extraction.registry import get_provider

    folder = Path(args.folder)
    try:
        res = extract_folder(folder, get_provider(args.provider))
    except ExtractionError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"EXTRACTION via '{args.provider}' - {len(res.documents)} document(s), "
          f"{len(res.fields)} field(s) (synthetic data only)")
    for f in res.fields:
        p = f.provenance
        box = "" if p.bbox is None else " box " + ",".join(f"{v:.0f}" for v in p.bbox)
        print(f"  {f.doc_id} | {f.name} = {f.value}  [{f.provider} p.{p.page}{box}]")
    for e in res.errors:
        print(f"  not extracted: {e}")
    truth = load_truth_case(folder)
    if truth is not None:
        sc = score_case(res.case, truth)
        print(f"field accuracy vs ground truth: {sc.accuracy * 100:.1f}% ({sc.correct}/{sc.total})")
    return 0 if not res.errors else 1


def _run_for(args: argparse.Namespace):
    from fmdesk.extraction import ExtractionError
    from fmdesk.extraction.registry import get_provider
    from fmdesk.pipeline import run_folder

    try:
        return run_folder(Path(args.folder), get_provider(args.provider))
    except ExtractionError as e:
        print(f"error: {e}", file=sys.stderr)
        return None


def cmd_bundle(args: argparse.Namespace) -> int:
    from fmdesk.outputs.bundle import build_bundle

    run = _run_for(args)
    if run is None:
        return 2
    entries = build_bundle(run, Path(args.out))
    print(f"wrote {args.out}: index + {len(entries)} document(s) (synthetic data only)")
    return 0


def cmd_note(args: argparse.Namespace) -> int:
    from fmdesk.outputs.file_note import render_file_note, render_file_note_pdf

    run = _run_for(args)
    if run is None:
        return 2
    out = Path(args.out)
    if out.suffix.lower() == ".pdf":
        render_file_note_pdf(run, out)
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_file_note(run), encoding="utf-8")
    print(f"wrote {args.out} (draft; for adviser review and sign-off - not advice)")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from fmdesk.evalharness import format_report, run_eval

    rep = run_eval(args.provider, args.seed)
    print(format_report(rep))
    return 0 if rep.passed else 1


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
    x = sub.add_parser("extract", help="read a folder of documents into facts with sources")
    x.add_argument("folder")
    x.add_argument("--provider", default="auto",
                   help="auto (text layer, OCR fallback) | text | ocr | fake | anthropic | gemini")
    x.set_defaults(func=cmd_extract)
    for cmd, fn, h, dflt in [("bundle", cmd_bundle, "write the indexed evidence bundle PDF", "bundle.pdf"),
                             ("note", cmd_note, "write the draft adviser file note (.md or .pdf)", "file_note.md")]:
        b = sub.add_parser(cmd, help=h)
        b.add_argument("folder")
        b.add_argument("--provider", default="auto")
        b.add_argument("--out", default=dflt)
        b.set_defaults(func=fn)
    e = sub.add_parser("eval", help="run every synthetic scenario through extraction and rules; report accuracy")
    e.add_argument("--provider", default="text")
    e.add_argument("--seed", type=int, default=DEFAULT_SEED)
    e.set_defaults(func=cmd_eval)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
