"""Free local OCR provider (Tesseract via pytesseract) for scanned PDFs and photos/images.

Install (Windows): see README 'OCR install'. Tesseract is Apache-2.0 and runs offline; nothing
leaves the machine. Lines come from Tesseract's own line grouping, so each field keeps the page
and bounding box of the line it was read from (PDF points for PDFs, pixels for image files)."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from fmdesk.extraction.parse import parse_lines
from fmdesk.extraction.types import IMAGE_SUFFIXES, ExtractedDocument, ExtractionError, Line

WIN_PATHS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
             r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]
RENDER_DPI = 250
# OCR is noisier than a text layer: confidence is the mean word confidence of the line (0-1)


def find_tesseract() -> str | None:
    env = os.environ.get("TESSERACT_CMD")
    if env and Path(env).exists():
        return env
    found = shutil.which("tesseract")
    if found:
        return found
    return next((p for p in WIN_PATHS if Path(p).exists()), None)


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return find_tesseract() is not None


def _prepare(img):  # PIL image -> greyscale, upscaled if small
    img = img.convert("L")
    if img.width < 1400:
        k = 1400 / img.width
        img = img.resize((int(img.width * k), int(img.height * k)))
    return img


def _ocr_page(img, page: int, scale: float) -> list[tuple[Line, float]]:
    import pytesseract

    data = pytesseract.image_to_data(img, config="--psm 6", output_type=pytesseract.Output.DICT)
    groups: dict[tuple[int, int, int], list[int]] = {}
    for i, txt in enumerate(data["text"]):
        if txt.strip() and float(data["conf"][i]) >= 0:
            groups.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)
    out: list[tuple[Line, float]] = []
    for idx in groups.values():
        idx.sort(key=lambda i: data["left"][i])
        x0 = min(data["left"][i] for i in idx)
        y0 = min(data["top"][i] for i in idx)
        x1 = max(data["left"][i] + data["width"][i] for i in idx)
        y1 = max(data["top"][i] + data["height"][i] for i in idx)
        conf = sum(float(data["conf"][i]) for i in idx) / len(idx) / 100
        out.append((Line(text=" ".join(data["text"][i] for i in idx), page=page,
                         bbox=tuple(round(v * scale, 2) for v in (x0, y0, x1, y1))), conf))  # type: ignore[arg-type]
    out.sort(key=lambda t: (t[0].page, t[0].bbox[1], t[0].bbox[0]))
    return out


def page_images(path: Path):
    """Yield (page_number, PIL image, coordinate scale to document units)."""
    from PIL import Image

    if path.suffix.lower() in IMAGE_SUFFIXES:
        with Image.open(path) as im:
            yield 1, im.copy(), 1.0
        return
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        for n, page in enumerate(pdf.pages, start=1):
            yield n, page.to_image(resolution=RENDER_DPI).original, 72 / RENDER_DPI


class OcrProvider:
    name = "ocr"

    def extract(self, path: Path) -> ExtractedDocument:
        try:
            import pytesseract
        except ImportError as e:
            raise ExtractionError("OCR needs the pytesseract package (pip install pytesseract)") from e
        cmd = find_tesseract()
        if cmd is None:
            raise ExtractionError("OCR needs the Tesseract program; see README 'OCR install'")
        pytesseract.pytesseract.tesseract_cmd = cmd
        lines: list[Line] = []
        confs: list[float] = []
        try:
            for n, img, scale in page_images(path):
                prepared = _prepare(img)
                k = scale * (img.width / prepared.width)
                for ln, c in _ocr_page(prepared, n, k):
                    lines.append(ln)
                    confs.append(c)
        except ExtractionError:
            raise
        except Exception as e:
            raise ExtractionError(f"could not run OCR on the file ({type(e).__name__})") from e
        if not lines:
            raise ExtractionError("OCR found no text in the file")
        return parse_lines(path.stem, lines, self.name,
                           confidence=round(sum(confs) / len(confs), 3))
