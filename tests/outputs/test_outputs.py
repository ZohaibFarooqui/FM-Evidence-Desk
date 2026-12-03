import pdfplumber
import pytest
from pypdf import PdfReader

from fmdesk.cli import main
from fmdesk.outputs.bundle import build_bundle
from fmdesk.outputs.file_note import render_file_note, render_file_note_pdf
from fmdesk.pipeline import run_folder
from fmdesk.extraction.fake import FakeProvider
from tests import guardrails as g


@pytest.fixture(scope="module")
def run_missing(tmp_path_factory):
    from fmdesk.synth import generate_case
    from fmdesk.synth.render import write_bundle
    d = tmp_path_factory.mktemp("m")
    b = generate_case("missing_month")
    write_bundle(b, d)
    return run_folder(d, FakeProvider()), b


def test_bundle_has_index_then_documents_in_order(tmp_path, rendered):
    folder, b = rendered["good_a"]
    run = run_folder(folder, FakeProvider())
    out = tmp_path / "bundle.pdf"
    entries = build_bundle(run, out)
    reader = PdfReader(str(out))
    src_pages = sum(len(PdfReader(str(p)).pages) for p in run.files.values())
    assert len(reader.pages) == 1 + src_pages
    roles = [e.role for e in entries]
    assert roles[0] == "Employer letter"
    assert roles.count("Payslip") == 6 and roles.count("Bank statement") == 6
    starts = [e.start_page for e in entries]
    assert starts == sorted(starts) and starts[0] == 2
    with pdfplumber.open(out) as pdf:
        index = pdf.pages[0].extract_text()
    for e in entries:
        assert e.doc_id in index
    assert "01/05/2026" in index and "31/05/2026" in index  # a period covered
    assert "SYNTHETIC" in index and "adviser" in index.lower()
    assert g.scan_text_for_banned(index) == []


def test_bundle_pages_carry_a_bundle_page_stamp(tmp_path, rendered):
    folder, _ = rendered["good_a"]
    run = run_folder(folder, FakeProvider())
    out = tmp_path / "b.pdf"
    build_bundle(run, out)
    with pdfplumber.open(out) as pdf:
        assert "Bundle page 2 of" in pdf.pages[1].extract_text()


def test_file_note_sections_and_disclaimer(run_missing):
    run, b = run_missing
    note = render_file_note(run)
    for h in ["DRAFT FILE NOTE", "for adviser review and sign-off", "not advice", "Facts and sources",
              "Rule outcomes", "Gap list", "Adviser sign-off"]:
        assert h.lower() in note.lower(), h
    assert "FMSE-2A" in note and "para 2(a)" in note
    assert "payslip missing for 07/2026" in note
    assert "net_pay" in note and "p.1" in note
    assert g.scan_text_for_banned(note) == []


def test_file_note_pdf_is_written(tmp_path, run_missing):
    run, _ = run_missing
    out = tmp_path / "note.pdf"
    render_file_note_pdf(run, out)
    with pdfplumber.open(out) as pdf:
        text = "\n".join(p.extract_text() for p in pdf.pages)
    assert "not advice" in text.lower()


def test_cli_bundle_and_note(tmp_path, capsys):
    assert main(["generate", "--scenario", "missing_month", "--out", str(tmp_path)]) == 0
    folder = str(tmp_path / "missing_month")
    assert main(["bundle", folder, "--provider", "text", "--out", str(tmp_path / "b.pdf")]) == 0
    assert main(["note", folder, "--provider", "text", "--out", str(tmp_path / "n.md")]) == 0
    assert (tmp_path / "b.pdf").stat().st_size > 1000
    assert "Gap list" in (tmp_path / "n.md").read_text(encoding="utf-8")
