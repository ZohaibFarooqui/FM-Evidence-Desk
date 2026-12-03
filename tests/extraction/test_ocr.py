import pytest
from PIL import Image

from fmdesk.extraction.accuracy import score_case
from fmdesk.extraction.assemble import extract_folder
from fmdesk.extraction.auto import AutoProvider
from fmdesk.extraction.ocr import OcrProvider, ocr_available, page_images
from fmdesk.synth.render import write_bundle
from fmdesk.synth import generate_case

pytestmark = pytest.mark.skipif(not ocr_available(), reason="Tesseract OCR is not installed (see README)")


def _scan_folder(tmp_path, scenario, as_pdf):
    """Replace the text PDFs with image-only scans (what a scanner or photo gives you)."""
    b = generate_case(scenario)
    files = write_bundle(b, tmp_path)
    for f in files:
        if f.suffix != ".pdf":
            continue
        pages = [im for _, im, _ in page_images(f)]
        pages = [im.convert("L") for im in pages]
        f.unlink()
        if as_pdf:
            pages[0].save(f, save_all=True, append_images=pages[1:], resolution=250)
        else:
            pages[0].save(f.with_suffix(".png"))
    return b


@pytest.mark.parametrize("scenario", ["good_a", "missing_statement", "good_b"])
def test_ocr_reads_image_scans_png(tmp_path, scenario):
    b = _scan_folder(tmp_path, scenario, as_pdf=False)
    res = extract_folder(tmp_path, OcrProvider())
    assert res.errors == []
    sc = score_case(res.case, b.case)
    assert sc.accuracy >= 0.98, sc.wrong[:5]
    assert all(f.provenance.bbox and f.provider == "ocr" and f.confidence for f in res.fields)


def test_auto_falls_back_to_ocr_for_image_only_pdf(tmp_path):
    b = _scan_folder(tmp_path, "good_a", as_pdf=True)
    res = extract_folder(tmp_path, AutoProvider())
    assert res.errors == []
    assert {d.provider for d in res.documents} == {"ocr"}
    assert score_case(res.case, b.case).accuracy >= 0.98


def test_auto_prefers_text_layer(rendered):
    folder, _ = rendered["good_a"]
    res = extract_folder(folder, AutoProvider())
    assert {d.provider for d in res.documents} == {"text_layer"}


def test_garbage_image_is_a_clean_error(tmp_path):
    p = tmp_path / "synth_blank.png"
    Image.new("L", (800, 600), 255).save(p)
    res = None
    with pytest.raises(Exception) as e:
        OcrProvider().extract(p)
    assert "OCR" in str(e.value) or "not recognised" in str(e.value)
