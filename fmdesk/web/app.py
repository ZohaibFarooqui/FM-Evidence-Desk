"""P6/P8 minimal demo web app (local only, no auth, synthetic data only).

Run: .venv\\Scripts\\python -m uvicorn fmdesk.web.app:create_app --factory --port 8000
Everything runs on this machine with free providers (text layer, local OCR, fake)."""
from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from fmdesk.extraction.assemble import DOC_SUFFIXES
from fmdesk.extraction.ocr import ocr_available
from fmdesk.extraction.registry import get_provider
from fmdesk.extraction.types import CaseContext, ExtractionError
from fmdesk.outputs.bundle import build_bundle, describe
from fmdesk.outputs.file_note import DISCLAIMER, render_file_note, render_file_note_pdf
from fmdesk.pipeline import CaseRun, run_files
from fmdesk.report import LABELS
from fmdesk.rules.base import Status
from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.synth.render import write_bundle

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


def _ruleset_version(run: CaseRun) -> str:
    return run.results[0].ruleset_version if run.results else ""


def run_json(rid: str, run: CaseRun, store: Store) -> dict:
    case = run.case
    models = {m.doc_id: m for m in [*case.payslips, *case.statements,
                                    *([case.employer_letter] if case.employer_letter else [])]}
    docs = []
    for doc_id, model in models.items():
        role, covers, _ = describe(model)
        src = run.files[doc_id]
        docs.append({"doc_id": doc_id, "role": role, "covers": covers, "filename": src.name,
                     "url": f"/api/runs/{rid}/documents/{doc_id}"})
    fields = [{"doc_id": f.doc_id, "doc_type": f.doc_type, "name": f.name, "value": f.value,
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
                                           "application_date": case.application_date.isoformat()},
        "documents": sorted(docs, key=lambda d: d["covers"]), "fields": fields, "rules": rules,
        "gaps": [g.model_dump() for g in run.gaps], "errors": run.extraction.errors,
        "needs_waiver": any(r.status == Status.CANNOT_TELL for r in run.results),
        "signoffs": store.signoffs.get(rid, []),
        "downloads": {"bundle": f"/api/runs/{rid}/bundle.pdf", "file_note_md": f"/api/runs/{rid}/file-note.md",
                      "file_note_pdf": f"/api/runs/{rid}/file-note.pdf"},
    }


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
        return [{"name": n, "description": r.description} for n, r in SCENARIOS.items()]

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
        return _finish(rid, files, req.provider, CaseContext(c.case_id, c.sponsor_name, c.category,
                                                               c.application_date), d)

    @app.post("/api/runs/upload")
    async def upload(files: list[UploadFile] = File(...), sponsor_name: str = Form(...),
                     category: str = Form("A"), application_date: str = Form(...),
                     provider: str = Form("auto")) -> JSONResponse:
        if category not in ("A", "B"):
            raise HTTPException(422, "category must be A or B")
        try:
            app_date = date.fromisoformat(application_date)
        except ValueError as e:
            raise HTTPException(422, "application_date must be YYYY-MM-DD") from e
        if not 0 < len(files) <= MAX_FILES:
            raise HTTPException(400, f"upload between 1 and {MAX_FILES} files")
        rid, d = store.new_dir()
        saved: list[Path] = []
        for up in files:
            name = Path(up.filename or "").name
            if not name.startswith("synth_") or Path(name).suffix.lower() not in DOC_SUFFIXES:
                raise HTTPException(400, "synthetic files only: names must start with synth_ "
                                         "and be PDF, PNG, JPG or TIFF")
            data = await up.read()
            if len(data) > MAX_FILE:
                raise HTTPException(400, "file too large (10 MB limit)")
            (d / name).write_bytes(data)
            saved.append(d / name)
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

