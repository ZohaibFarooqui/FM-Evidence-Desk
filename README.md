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

## Extraction (P2)

Documents are read into the same `Case` structure the rules use, with provenance (document,
page, bounding box or line) on every field. Everything below is free and offline by default.

```
.venv\Scripts\python -m fmdesk generate --scenario good_a --out data/synthetic
.venv\Scripts\python -m fmdesk extract data/synthetic/good_a                 # auto: text layer, OCR fallback
.venv\Scripts\python -m fmdesk extract data/synthetic/good_a --provider fake # replay the truth file
```

Providers: `auto` (default: text layer for text PDFs, local OCR for scans and images), `text`,
`ocr`, `fake` (tests and demos), and two optional hosted adapters that are OFF unless a key is set:
`anthropic` (`ANTHROPIC_API_KEY`, model via `FMDESK_ANTHROPIC_MODEL`; `pip install -e ".[llm]"`) and
`gemini` (`GEMINI_API_KEY`, model via `FMDESK_GEMINI_MODEL`, free tier). Hosted providers accept
`synth_*` files only and are never called by the tests (they are mocked).

### OCR install (Windows, free)

OCR uses Tesseract (Apache-2.0, runs offline). `pip install -e ".[dev]"` installs `pytesseract`;
you also need the Tesseract program:

1. `winget install --id UB-Mannheim.TesseractOCR` (or the installer from the UB Mannheim builds).
2. Default location `C:\Program Files\Tesseract-OCR	esseract.exe` is found automatically; otherwise
   put it on `PATH` or set `TESSERACT_CMD` to the full path.
3. Check with `tesseract --version`. OCR tests are skipped when Tesseract is not installed.

## Layout

- `fmdesk/models.py` structured case data and provenance (the shape a later extraction step must fill)
- `fmdesk/synth/` seeded synthetic case generator, ground truth, PDF rendering
- `fmdesk/rules/` one module per FM-SE paragraph or guidance category, plain Python
- `fmdesk/reconcile/` payslip net pay to bank credit matching
- `fmdesk/extraction/` document to structured facts with provenance (fake, text layer, OCR, optional hosted)
- `fmdesk/report.py`, `fmdesk/cli.py` adviser-facing report and CLI
- `rules/2026-04-11/` dated rule metadata and thresholds (data, not code)

## Outputs (P5)

```
.venv\Scripts\python -m fmdesk bundle data/synthetic/good_a --out bundle.pdf   # index page + documents in order
.venv\Scripts\python -m fmdesk note data/synthetic/good_a --out file_note.md   # or .pdf; draft for adviser sign-off
```

## Evaluation (P7)

```
.venv\Scripts\python -m fmdesk eval          # every synthetic scenario: extraction + rules vs planted defects
```

Reports key-field accuracy (gate: at least 98%, kill line 95%) and gap agreement (gate: at least 90%),
plus kappa and the false-pass and false-defect rates. Exit code 1 when below the gates. The same check
runs in the test suite (`tests/test_eval.py`). Synthetic accuracy overstates real accuracy.
