# FM EVIDENCE DESK (working name) — PROJECT BIBLE (adapted from chapter 16 section 3)

## 1. WHAT THIS IS

A checking and indexing tool for regulated UK immigration advisers (IAA-registered
advisers and SRA-regulated solicitors). It prepares and cross-checks the financial
evidence for an Appendix FM application (Appendix FM-SE prescribes the documents):
it extracts every figure with a link to its source page, reconciles payslips against
bank statements across the required periods, lists gaps against each rule, and builds
an indexed bundle and a draft file note. The adviser reviews, corrects and signs off.

It is NOT an adviser. It never says an applicant qualifies, never says a requirement is
"met", never predicts success, never files anything, and has no applicant-facing screen.

Status: a VALIDATION CANDIDATE (score 42/100), not a proven business. Work is gated:
see docs/gates.md. Do not start a milestone marked GATED until the founder has
recorded the gate as passed there.

Spec: UK_AI_VENTURE_RESEARCH chapters 07 (product), 08 (architecture), 09 (legal),
12 (validation). Where this file and a chapter disagree, ask the founder.

## 2. STACK (reuse the team's stack; this is a SEPARATE codebase from OpesFlux)

Backend: Python 3.11+, FastAPI (async), SQLAlchemy 2.0 async + Alembic, PostgreSQL 15+,
Pydantic v2, pytest + pytest-asyncio, ruff, mypy (strict on app/rules and app/extraction).
Frontend: React 18 + Vite 5, JAVASCRIPT ONLY (no TypeScript), React Router 6,
TanStack Query 5, Zustand 4, Tailwind 3, React Hook Form + Zod, Axios, Vitest.
Auth: JWT access token (15 min, memory only, NEVER localStorage) + 7-day httpOnly refresh
cookie; TOTP MFA required; invitation-only accounts; NO public registration.
Jobs: a Postgres `jobs` table polled with SELECT ... FOR UPDATE SKIP LOCKED and a small
worker process. NOT FastAPI BackgroundTasks (jobs must survive restarts). No Celery.
LLM: behind ONE interface (app/extraction/provider.py). Providers: `fake` (tests, CI),
`anthropic` (synthetic runs only until the go-live condition in section 7 is met).
Money: NUMERIC(12,2) in the database, Decimal in Python. Never float for money.
Dates: Europe/London calendar dates stored as DATE, never server-clock timestamps for
rule logic. The 28-day test and period tests use dates supplied with the case.
Primary keys: UUID. Every table has id, firm_id, created_at, updated_at.

## 3. ARCHITECTURE RULES (from chapter 08 — never break these)

1. THE MODEL ONLY EXTRACTS. An LLM reads page images into schema-validated JSON with a
   source region and a confidence value. It never makes a pass/defect/cannot-tell
   decision, never calculates income, never writes legal text, never writes the file note.
2. RULES ARE PLAIN PYTHON. Every FM-SE check lives in app/rules/, reads versioned rule
   data files (rules/<version>/*.yaml) and returns exactly one of: pass | defect |
   cannot_tell. Every result carries: rule id, paragraph citation, input fact ids,
   rule-set version, human-readable message. No rule imports an LLM client (enforced by
   an import-linter test).
3. PROVENANCE FOR EVERY FACT. A fact stores document, page, bounding region, the extraction
   it came from, model name + version, prompt version, run id. No orphan facts. The review
   screen shows the source crop beside the value.
4. ONE WRITE PATH. Facts are created or changed only through app/services/facts.py,
   whether the model, the adviser or a keyed correction supplies the value. A fact is
   "confirmed" only after a named user confirms it (confirm before write).
5. THREE OUTPUT STATES, NEVER "MET". Output wording never uses: approved, compliant,
   requirement met, passes, eligible, likely to succeed. A banned-phrase test scans
   templates, API strings and UI strings and fails the build on any match.
6. HUMAN SIGN-OFF IS STRUCTURAL. A bundle cannot be signed off while any fact is
   unconfirmed or any rule result is cannot_tell without a recorded waiver (reason +
   user). Sign-off stores user, time, bundle version, rule-set version.
7. ROW-LEVEL SECURITY. Every table with firm_id has an RLS policy; every request runs
   SET LOCAL app.current_firm_id. A test proves firm A cannot read or write firm B on
   every such table (tests/security/test_rls_all_tables.py discovers tables
   automatically so a new table without a policy fails CI).
8. UK DATA RESIDENCY. Storage, database and workers run in a UK region. No document
   content leaves it except to the LLM provider, and only once in-region inference is
   verified (section 7). No analytics tool receives document content. Logs contain no
   personal data and no extracted values.
9. AUDIT LOG. Append-only `audit_events` (actor, action, object, before/after hashes, IP).
   The application database role has INSERT and SELECT only on it. Every upload, view,
   fact change, rule run, waiver, sign-off, export and admin access writes an event.
10. THRESHOLDS ARE DATA. The financial threshold (for example £29,000 from 11 April 2024;
    £18,600 for the earlier cohort; child supplements) lives in dated config with a
    source reference, never in code.
11. NO RAG, NO VECTOR DB, NO AGENT LOOP. The pipeline is fixed: classify, extract, verify,
    check, report. Do not add these without a founder-approved design note.
12. SCOPE IS FINANCIAL EVIDENCE ONLY. Reject or warn on medical, criminality and
    asylum-claim documents. Never infer religion, health, political opinion or ethnicity
    from transactions or names; mask those fields from extraction schemas.

## 4. DELIBERATE DEPARTURES FROM THE OPESFLUX CONVENTIONS

- Soft delete applies to business records. CLIENT FILES use cryptographic erasure:
  per-case data key; destroying the key erases the case on schedule. No hard-delete
  of audit events (they hold no content).
- Background work uses the Postgres jobs table, not BackgroundTasks.
- Commit and push to `origin main` after every verified change (full test suite green),
  as in the team's other repos. Remote: https://github.com/ZohaibFarooqui/FM-Evidence-Desk.

## 5. CODING CONVENTIONS

- Routers handle HTTP only; business logic is in app/services/; rules in app/rules/;
  extraction in app/extraction/. Routers never import app/rules or app/extraction directly.
- async/await in routers and services. Pydantic models for all request/response; never
  return ORM objects. Errors: { "detail": "human readable message" } and validation
  errors name the field.
- Lists return { items, total, page, limit }. REST under /api/v1.
- Frontend: functional components; every API call through src/api/ with TanStack Query;
  forms with React Hook Form + Zod; money and dates only through formatCurrency() and
  formatDate() (en-GB; the case's dates are calendar dates, not timestamps).
- Test-first: write the failing test, run it, show it failing, then implement.
- Small commits, one concern each, message "feat:", "fix:", "test:", "chore:".
- Type hints on all Python. ruff and mypy must pass. No TODO without an issue note.

## 6. COMMANDS

Backend (from /backend): `pytest -q` (all unit tests); `pytest tests/rules -q` (rules,
one test module per FM-SE paragraph); `pytest tests/security -q` (RLS, audit, banned
phrases); `ruff check . && mypy app/rules app/extraction`;
`alembic revision --autogenerate -m "..."` then `alembic upgrade head`.
Evaluation: `python -m evalharness run --set synthetic_frozen --provider fake` (CI) and
`python -m evalharness run --set synthetic_frozen --provider anthropic --max-spend-gbp 5`
(founder only). Synthetic data: `python -m synthgen build --seed 20261203 --out data/synthetic`.
Frontend (from /frontend): `npm run dev`, `npm run test`, `npm run lint`.

## 7. DATA-HANDLING RULES

- SYNTHETIC ONLY in development, tests, CI, prompts and fixtures. Synthetic files live in
  data/synthetic/ and are named synth_*. Never create, request, paste or process a real
  person's document. If you see something that looks real, stop and tell the founder.
- Real client files may be processed only after, in writing: DPIA complete, DPA signed
  with that firm, solicitor's opinion received, and in-region London inference verified
  on the provider's model card. Check docs/gates.md; if it does not say so, the answer is no.
- No training, fine-tuning or benchmarking on client data. Corrections from consented
  firms enter evaluation sets only under a recorded consent (table `consents`).
- Engineers (including those in Pakistan) work on synthetic data only. Production access
  is break-glass: time-limited, reason-coded, logged, visible to the firm.
- Never log extracted values, names, account numbers or document text.
- Secrets: `.env` is never committed or read. Use `.env.example` placeholders.

## 8. WHAT CLAUDE MUST NEVER DO

- Never deploy, change DNS, create cloud resources, or touch production without the founder's approval. (Pushing to `origin main` is expected.)
- Never send an email, post a message, sign up for a service, or buy anything.
- Never read, print or commit `.env` files, keys or tokens.
- Never use real documents, or fetch documents from the internet into the repo.
- Never let a model decide a rule outcome, compute a counted income figure, or write
  advice-like text. Never output "requirement met", "eligible", "approved", "compliant".
- Never change a rule file's paragraph reference, effective date or review_status to make
  a test pass. Only the founder (after solicitor review) may set solicitor_reviewed.
- Never loosen a test, threshold or evaluation margin to get green; report the failure.
- Never add a dependency that phones home, adds analytics, or is unlicensed for
  commercial use, without asking.
- Never expand scope (self-employment, conveyancing, consumer features, client upload
  links) without a gate recorded in docs/gates.md.
- When unsure about legal wording or a paragraph number: stop and ask. Do not guess.

## 9. ADAPTATIONS FOR THE CURRENT SLICE (prototype P0, P1, P3-core, P4)

The chapter 16 text above describes the eventual stack. This repository currently holds a
small, dependency-light prototype. Where they differ, THIS section wins until the founder says otherwise.

- Single flat Python package `fmdesk/` (not yet `backend/app/`). Dependencies: pydantic,
  pyyaml, reportlab, pytest. No FastAPI, database, frontend or LLM yet.
- Layout: `fmdesk/synth/` (P1 generator), `fmdesk/rules/` (P3, one module per paragraph,
  one test module per rule), `fmdesk/reconcile/` (P4), `fmdesk/report.py`, `fmdesk/cli.py`.
  Rule data: `rules/2026-04-11/*.yaml` (all `review_status: unreviewed`; the engine refuses
  to run them unless demo mode is on).
- Commands (PowerShell or Git Bash, from the repo root, venv at `.venv`):
  `.venv/Scripts/python -m pytest` and `.venv/Scripts/python -m fmdesk demo`.
- The reconciliation consumes structured case data (`fmdesk/models.py`). A later extraction
  step (P2) must produce the same `Case` structures with provenance; do not add LLM code to
  `fmdesk/rules` or `fmdesk/reconcile` (a test enforces this).
- Output wording: the three states are pass | defect | cannot_tell (plus out_of_scope).
  Reports describe evidence as present, missing or inconsistent, for adviser review. The
  banned-phrase test scans `fmdesk/` and `rules/`.
- Commit, then push to `origin main` once the suite passes. Commit messages end with the
  harness Co-Authored-By line.
- Citation status: every paragraph reference is marked "solicitor to verify" (chapter 08 C1:
  the guidance cites 1(n) for the gross-versus-net rule, an automated reading of the live
  page suggested 1(k)). Do not "fix" a reference to make a test pass.
- Python note: chapter 16 says 3.11+; `requires-python` is >=3.11 and the venv uses 3.12.
