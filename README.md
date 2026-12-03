# FM Evidence Desk (working name)

An evidence-checking tool for UK immigration advisers preparing Appendix FM partner-visa
applications. It cross-checks the FM-SE financial evidence (payslips, bank statements,
employer letter), reports what is **present, missing or inconsistent**, cites the rule
each check implements, and lists gaps for the adviser. It never states whether anyone
qualifies and never gives advice. The adviser reviews and decides.

**Synthetic data only.** Read [DATA_HANDLING.md](DATA_HANDLING.md) first. Every person,
employer and document here is invented. Rules are `unreviewed` until a solicitor signs
them off (`docs/rule-review-log.md`), so they run only in demo mode.

## Status

Slice 1 of the prototype: P0 guardrails, P1 synthetic generator, P3 core rules (Category A,
Category B), P4 reconciliation, and a command-line demo. No LLM extraction, UI, database
or deployment yet. See `CLAUDE.md` section 9.

## Setup (Windows, Git Bash or PowerShell)

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

(Git Bash: `.venv/Scripts/python`.)

## Run

```
.venv\Scripts\python -m fmdesk demo                    # generate cases, check, print report
.venv\Scripts\python -m fmdesk demo --scenario missing_month
.venv\Scripts\python -m fmdesk demo --render           # also write PDFs to data/synthetic/
.venv\Scripts\python -m fmdesk generate --seed 20261203 --out data/synthetic
.venv\Scripts\python -m pytest                         # whole suite
.venv\Scripts\python -m pytest tests/rules             # one test module per rule
```

## Layout

- `fmdesk/models.py` structured case data and provenance (the shape a later extraction step must fill)
- `fmdesk/synth/` seeded synthetic case generator, ground truth, PDF rendering
- `fmdesk/rules/` one module per FM-SE paragraph or guidance category, plain Python
- `fmdesk/reconcile/` payslip net pay to bank credit matching
- `fmdesk/report.py`, `fmdesk/cli.py` adviser-facing report and CLI
- `rules/2026-04-11/` dated rule metadata and thresholds (data, not code)
