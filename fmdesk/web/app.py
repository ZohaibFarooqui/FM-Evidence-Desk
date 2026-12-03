"""P6/P8 minimal demo web app (local only, no auth, synthetic data only).

Run: .venv\\Scripts\\python -m uvicorn fmdesk.web.app:create_app --factory --port 8000
Everything runs on this machine with free providers (text layer, local OCR, fake)."""
from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from fmdesk.extraction.assemble import DOC_SUFFIXES
from fmdesk.extraction.ocr import ocr_available
from fmdesk.extraction.registry import get_provider
from fmdesk.extraction.types import CaseContext, ExtractionError
from fmdesk.outputs.bundle import build_bundle, describe
from fmdesk.outputs.file_note import DISCLAIMER, render_file_note, render_file_note_pdf
from fmdesk.pipeline import CaseRun, run_files
from fmdesk.report import LABELS, Gap
from fmdesk.rules.base import Status
from fmdesk.rules.loader import load_ruleset
from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.synth.render import write_bundle
from fmdesk.web.helpers import (
    build_client_request,
    explain_period,
    explain_period_for_case,
    format_uk_date,
    month_end,
    month_name,
    months_from_filenames,
    parse_uk_date,
    prefill_for_filenames,
    prefill_from_truth,
)

BANNER = "Demo — synthetic data only"
STATIC = Path(__file__).with_name("static")
RUN_ID = re.compile(r"^[0-9a-f]{12}$")
MAX_FILE = 10 * 1024 * 1024
MAX_FILES = 40
LOCAL_PROVIDERS = ["auto", "text", "ocr", "fake"]  # hosted providers are deliberately not offered here
DEFAULT_DIR = Path(os.environ.get("FMDESK_DEMO_DIR", Path("data") / "demo"))


class RunRequest(BaseModel):
    scenario: str
    provider: str = "auto"
    application_date: str | None = None  # DD/MM/YYYY; defaults to the scenario's own date
    sponsor_name: str | None = None
    category: str | None = None


class PrefillRequest(BaseModel):
    filenames: list[str] = Field(default_factory=list, max_length=200)
    truth: dict | None = None


class PeriodRequest(BaseModel):
    application_date: str
    category: str = "A"
    scenario: str | None = None
    filenames: list[str] = Field(default_factory=list, max_length=200)
    employment_start: str | None = None


class SignoffRequest(BaseModel):
    initials: str = Field(pattern=r"^[A-Za-z]{2,4}$")
    waiver_reason: str | None = Field(default=None, max_length=300)


class Store:
    def __init__(self, base: Path):
        self.base = base
        self.runs: dict[str, tuple[CaseRun, Path]] = {}
        self.signoffs: dict[str, list[dict]] = {}
        self.lock = threading.Lock()
        base.mkdir(parents=True, exist_ok=True)

    @property
    def log(self) -> Path:
        return self.base / "audit_log.jsonl"

    def new_dir(self) -> tuple[str, Path]:
        rid = uuid.uuid4().hex[:12]
        d = self.base / "runs" / rid
        d.mkdir(parents=True)
        return rid, d

    def get(self, rid: str) -> tuple[CaseRun, Path]:
        if not RUN_ID.match(rid) or rid not in self.runs:
            raise HTTPException(404, "run not found")
        return self.runs[rid]


def _doc_title(model: object, role: str) -> str:
    start = getattr(model, "pay_period_start", None) or getattr(model, "period_start", None)
    return f"{role}, {month_name((start.year, start.month))}" if start else role


def _tidy_gaps(run: CaseRun) -> list[Gap]:
    """Threshold rule metadata (source, notes) is not a gap: show the rule's own message instead."""
    out = [g for g in run.gaps
           if not (g.rule_ids == ["FMSE-THRESHOLD"] and g.text.startswith(("threshold source:", "note:")))]
    for r in run.results:
        if r.rule_id == "FMSE-THRESHOLD" and r.status == Status.DEFECT:
            out.append(Gap(kind="inconsistent", rule_id=r.rule_id, citation=r.citation, text=r.message,
                           rule_ids=[r.rule_id], citations=[r.citation]))
    return out


def _ruleset_version(run: CaseRun) -> str:
    return run.results[0].ruleset_version if run.results else ""


GROUPS = {"employer_letter": "Employer letter", "payslip": "Payslips", "bank_statement": "Bank statements"}
KEY_FIELDS = {
    "employer_letter": {"employer_name", "gross_annual_salary", "employment_start", "letter_date"},
    "payslip": {"employer_name", "pay_date", "gross_pay", "net_pay"},
    "bank_statement": {"institution", "account_holders", "period_start", "period_end"},
}


def _summary(run: CaseRun) -> dict:
    counts = {"pass": 0, "defect": 0, "cannot_tell": 0, "out_of_scope": 0}
    for r in run.results:
        counts[r.status.value] += 1
    issues = counts["defect"] + counts["cannot_tell"]
    if issues == 0:
        headline, tone = "No issues found, for adviser review", "ok"
    else:
        headline, tone = f"{issues} issue{'s' if issues != 1 else ''} to review", "review"
    case = run.case
    fig = next((r.counted_figure for r in run.results if r.rule_id.endswith("-FIGURE")
                and r.counted_figure is not None), None)
    thr = load_ruleset().threshold_for(case.application_date, case.threshold_cohort)
    period = explain_period_for_case(case)
    return {"counts": counts, "issues": issues, "headline": headline, "tone": tone,
            "required_period": period["required_label"],
            "counted_figure": f"{fig:.2f}" if fig is not None else None,
            "threshold": f"{thr.amount:.2f}", "threshold_cohort": thr.cohort, "threshold_source": thr.source,
            "figure_vs_threshold": None if fig is None else ("at_or_above" if fig >= thr.amount else "below")}


def run_json(rid: str, run: CaseRun, store: Store) -> dict:
    case = run.case
    models = {m.doc_id: m for m in [*case.payslips, *case.statements,
                                    *([case.employer_letter] if case.employer_letter else [])]}
    docs = []
    for doc_id, model in models.items():
        role, covers, _ = describe(model)
        src = run.files[doc_id]
        docs.append({"doc_id": doc_id, "role": role, "covers": covers, "filename": src.name,
                     "title": _doc_title(model, role),
                     "url": f"/api/runs/{rid}/documents/{doc_id}"})
    fields = [{"doc_id": f.doc_id, "doc_type": f.doc_type, "name": f.name, "value": f.value,
               "group": GROUPS.get(f.doc_type, "Other"), "key": f.name in KEY_FIELDS.get(f.doc_type, set()),
               "page": f.provenance.page, "bbox": f.provenance.bbox, "confidence": f.confidence,
               "provider": f.provider, "source_url": f"/api/runs/{rid}/documents/{f.doc_id}"}
              for f in run.extraction.fields]
    rules = [{"rule_id": r.rule_id, "title": r.title, "citation": r.citation, "status": r.status.value,
              "label": LABELS[r.status], "message": r.message, "items": r.items, "sources": r.input_refs,
              "review_status": r.review_status, "verify_note": r.verify_note} for r in run.results]
    return {
        "id": rid, "banner": BANNER, "notice": f"Draft for adviser review. {DISCLAIMER} Rules are unreviewed "
        "(demo mode); every citation is for the solicitor to verify.",
        "provider": run.provider, "case": {"case_id": case.case_id, "sponsor_name": case.sponsor_name,
                                           "category": case.category,
                                           "application_date": case.application_date.isoformat(),
                                           "application_date_display": format_uk_date(case.application_date)},
        "summary": _summary(run), "period": explain_period_for_case(case),
        "client_request": build_client_request(case, run.results),
        "documents": sorted(docs, key=lambda d: d["covers"]), "fields": fields, "rules": rules,
        "gaps": [g.model_dump() for g in _tidy_gaps(run)], "viewer_scale": PAGE_DPI / 72, "errors": run.extraction.errors,
        "needs_waiver": any(r.status == Status.CANNOT_TELL for r in run.results),
        "signoffs": store.signoffs.get(rid, []),
        "downloads": {"bundle": f"/api/runs/{rid}/bundle.pdf", "file_note_md": f"/api/runs/{rid}/file-note.md",
                      "file_note_pdf": f"/api/runs/{rid}/file-note.pdf"},
    }


TRUTH_NAME = re.compile(r"^synth_[a-z0-9_]+_truth\.json$")
PAGE_DPI = 120


def _uk_date(text: str):  # noqa: ANN202
    try:
        return parse_uk_date(text)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


def _latest_end(months: list[tuple[int, int]]):  # noqa: ANN202
    return month_end(max(months)) if months else None


def _render_page(path: Path, page: int, rect: tuple[float, ...] | None) -> bytes:
    from PIL import Image, ImageDraw

    if path.suffix.lower() == ".pdf":
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            if not 1 <= page <= len(pdf.pages):
                raise HTTPException(404, "page not found")
            img = pdf.pages[page - 1].to_image(resolution=PAGE_DPI).original.convert("RGBA")
        scale = PAGE_DPI / 72
    else:
        if page != 1:
            raise HTTPException(404, "page not found")
        img = Image.open(path).convert("RGBA")
        rect, scale = None, 1.0  # image boxes are not in PDF points: show the page without a box
    if rect:
        pad = 3
        x0, top, x1, bottom = (v * scale for v in rect)
        box = (x0 - pad, top - pad, x1 + pad, bottom + pad)
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).rectangle(box, fill=(255, 196, 0, 90), outline=(214, 120, 0, 255), width=2)
        img = Image.alpha_composite(img, layer)
    out = BytesIO()
    img.convert("RGB").save(out, format="PNG")
    return out.getvalue()


def _provider(name: str):
    if name not in LOCAL_PROVIDERS:
        raise HTTPException(400, f"provider must be one of {', '.join(LOCAL_PROVIDERS)}")
    try:
        return get_provider(name)
    except ExtractionError as e:
        raise HTTPException(400, str(e)) from e


def create_app(data_dir: Path | None = None) -> FastAPI:
    store = Store(Path(data_dir) if data_dir else DEFAULT_DIR)
    app = FastAPI(title="FM Evidence Desk demo (synthetic data only)", docs_url=None, redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/api/scenarios")
    def scenarios() -> list[dict]:
        out = []
        for n, r in SCENARIOS.items():
            c = generate_case(n).case
            out.append({"name": n, "description": r.description,
                        "prefill": prefill_from_truth({"case": c.model_dump(mode="json")}),
                        "period": explain_period_for_case(c)})
        return out

    @app.get("/api/providers")
    def providers() -> list[dict]:
        return [{"name": "auto", "label": "Automatic: text layer, local OCR for scans", "available": True},
                {"name": "text", "label": "Text layer (PDF)", "available": True},
                {"name": "ocr", "label": "Local OCR (Tesseract)", "available": ocr_available()},
                {"name": "fake", "label": "Fake: replay the scenario truth file", "available": True}]

    def _finish(rid: str, files: list[Path], provider: str, ctx: CaseContext, d: Path) -> JSONResponse:
        try:
            run = run_files(files, _provider(provider), ctx)
        except ExtractionError as e:
            raise HTTPException(422, str(e)) from e
        if not run.extraction.documents:
            raise HTTPException(422, "no document could be read: " + "; ".join(run.extraction.errors))
        store.runs[rid] = (run, d)
        return JSONResponse(run_json(rid, run, store))

    @app.post("/api/runs")
    def create_run(req: RunRequest) -> JSONResponse:
        if req.scenario not in SCENARIOS:
            raise HTTPException(404, "unknown scenario")
        rid, d = store.new_dir()
        bundle = generate_case(req.scenario)
        write_bundle(bundle, d)
        files = [f for f in d.iterdir() if f.suffix == ".pdf"]
        c = bundle.case
        app_date = _uk_date(req.application_date) if req.application_date else c.application_date
        category = req.category or c.category
        if category not in ("A", "B"):
            raise HTTPException(422, "category must be A or B")
        return _finish(rid, files, req.provider, CaseContext(
            c.case_id, (req.sponsor_name or c.sponsor_name).strip(), category, app_date), d)  # type: ignore[arg-type]

    @app.post("/api/prefill")
    def prefill(req: PrefillRequest) -> dict:
        """Details for the form, from the scenario's truth file (uploaded, or recovered from the names)."""
        pre = None
        if req.truth is not None:
            try:
                pre = prefill_from_truth(req.truth)
            except (KeyError, ValueError, TypeError) as e:
                raise HTTPException(422, "that truth file could not be read") from e
            by_name = prefill_for_filenames(req.filenames)
            pre["scenario"] = by_name["scenario"] if by_name else None
        else:
            pre = prefill_for_filenames(req.filenames)
        if pre is None:
            return {"matched": False}
        pays, stmts, _ = months_from_filenames(req.filenames)
        start = None
        if pre["scenario"]:
            c = generate_case(pre["scenario"]).case
            start = c.employer_letter.employment_start if c.employer_letter else None
        period = explain_period(parse_uk_date(pre["application_date"]), pre["category"], start, pays, stmts,
                                latest_statement=_latest_end(stmts))
        return {"matched": True, **pre, "period": period}

    @app.post("/api/period")
    def period(req: PeriodRequest) -> dict:
        """Explain what an application date means for the required months (used while editing the date)."""
        if req.category not in ("A", "B"):
            raise HTTPException(422, "category must be A or B")
        d = _uk_date(req.application_date)
        if req.scenario:
            if req.scenario not in SCENARIOS:
                raise HTTPException(404, "unknown scenario")
            c = generate_case(req.scenario).case
            start = c.employer_letter.employment_start if c.employer_letter else None
            return explain_period(d, req.category, start, [(p.pay_period_start.year, p.pay_period_start.month)
                                                           for p in c.payslips],
                                  [(x.period_start.year, x.period_start.month) for x in c.statements],
                                  max((p.pay_date for p in c.payslips), default=None),
                                  max((x.period_end for x in c.statements), default=None))
        pays, stmts, _ = months_from_filenames(req.filenames)
        start = None
        if req.employment_start:
            start = _uk_date(req.employment_start)
        else:
            found = prefill_for_filenames(req.filenames)
            if found and found["scenario"]:
                le = generate_case(found["scenario"]).case.employer_letter
                start = le.employment_start if le else None
        return explain_period(d, req.category, start, pays, stmts, latest_statement=_latest_end(stmts))

    @app.post("/api/runs/upload")
    async def upload(files: list[UploadFile] = File(...), sponsor_name: str = Form(...),
                     category: str = Form("A"), application_date: str = Form(...),
                     provider: str = Form("auto")) -> JSONResponse:
        if category not in ("A", "B"):
            raise HTTPException(422, "category must be A or B")
        try:
            app_date = parse_uk_date(application_date)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        if not 0 < len(files) <= MAX_FILES:
            raise HTTPException(400, f"upload between 1 and {MAX_FILES} files")
        rid, d = store.new_dir()
        saved: list[Path] = []
        for up in files:
            name = Path(up.filename or "").name
            if TRUTH_NAME.match(name):  # kept beside the documents for the fake reader; not a document
                data = await up.read()
                if len(data) <= MAX_FILE:
                    (d / name).write_bytes(data)
                continue
            if not name.startswith("synth_") or Path(name).suffix.lower() not in DOC_SUFFIXES:
                raise HTTPException(400, "synthetic files only: names must start with synth_ "
                                         "and be PDF, PNG, JPG or TIFF")
            data = await up.read()
            if len(data) > MAX_FILE:
                raise HTTPException(400, "file too large (10 MB limit)")
            (d / name).write_bytes(data)
            saved.append(d / name)
        if not saved:
            raise HTTPException(400, "upload at least one document (PDF, PNG, JPG or TIFF)")
        ctx = CaseContext(f"upload_{rid}", sponsor_name.strip(), category, app_date)  # type: ignore[arg-type]
        return _finish(rid, saved, provider, ctx, d)

    @app.get("/api/runs/{rid}")
    def get_run(rid: str) -> JSONResponse:
        run, _ = store.get(rid)
        return JSONResponse(run_json(rid, run, store))

    @app.get("/api/runs/{rid}/documents/{doc_id}")
    def document(rid: str, doc_id: str) -> FileResponse:
        run, _ = store.get(rid)
        f = run.files.get(doc_id)
        if f is None:
            raise HTTPException(404, "document not found")
        media = "application/pdf" if f.suffix.lower() == ".pdf" else f"image/{f.suffix.lower().lstrip('.')}"
        return FileResponse(f, media_type=media, content_disposition_type="inline")

    @app.get("/api/runs/{rid}/documents/{doc_id}/page/{page}.png")
    def page_image(rid: str, doc_id: str, page: int, box: str | None = None) -> Response:
        """One page as a PNG, with the source box highlighted (x0,top,x1,bottom in PDF points)."""
        run, _ = store.get(rid)
        f = run.files.get(doc_id)
        if f is None:
            raise HTTPException(404, "document not found")
        rect = None
        if box:
            try:
                rect = tuple(float(v) for v in box.split(","))
                if len(rect) != 4:
                    raise ValueError
            except ValueError as e:
                raise HTTPException(422, "box must be four numbers: x0,top,x1,bottom") from e
        return Response(_render_page(f, page, rect), media_type="image/png",
                        headers={"Cache-Control": "private, max-age=300"})

    @app.get("/api/runs/{rid}/bundle.pdf")
    def bundle(rid: str) -> FileResponse:
        run, d = store.get(rid)
        out = d / "evidence_bundle.pdf"
        build_bundle(run, out)
        return FileResponse(out, media_type="application/pdf", filename=f"synth_bundle_{rid}.pdf")

    @app.get("/api/runs/{rid}/file-note.md")
    def note_md(rid: str) -> PlainTextResponse:
        run, _ = store.get(rid)
        return PlainTextResponse(render_file_note(run), media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="synth_file_note_{rid}.md"'})

    @app.get("/api/runs/{rid}/file-note.pdf")
    def note_pdf(rid: str) -> FileResponse:
        run, d = store.get(rid)
        out = d / "file_note.pdf"
        render_file_note_pdf(run, out)
        return FileResponse(out, media_type="application/pdf", filename=f"synth_file_note_{rid}.pdf")

    @app.post("/api/runs/{rid}/signoff")
    def signoff(rid: str, req: SignoffRequest) -> dict:
        run, _ = store.get(rid)
        cannot = sum(r.status == Status.CANNOT_TELL for r in run.results)
        waiver = (req.waiver_reason or "").strip()
        if cannot and not waiver:
            raise HTTPException(400, f"{cannot} rule result(s) are 'cannot tell': record a waiver reason to sign off")
        entry = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "run_id": rid,
                 "case_id": run.case.case_id, "initials": req.initials.upper(),
                 "ruleset_version": _ruleset_version(run), "provider": run.provider,
                 "defects": sum(r.status == Status.DEFECT for r in run.results), "cannot_tell": cannot,
                 "gaps": len(run.gaps), "waiver_reason": waiver or None}
        with store.lock:
            with store.log.open("a", encoding="utf-8") as fh:  # append-only; counts and ids only
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
            store.signoffs.setdefault(rid, []).append(entry)
        return entry

    return app

