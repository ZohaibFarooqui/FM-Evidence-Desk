"""Local text-layer extractor for text PDFs (pdfplumber). Free, offline, deterministic."""
from __future__ import annotations

from pathlib import Path

from fmdesk.extraction.parse import parse_lines
from fmdesk.extraction.types import ExtractedDocument, ExtractionError, Line

MIN_TEXT_CHARS = 20


class NoTextLayer(ExtractionError):
    pass


def read_text_lines(path: Path) -> list[Line]:
    import pdfplumber

    lines: list[Line] = []
    try:
        with pdfplumber.open(path) as pdf:
            for n, page in enumerate(pdf.pages, start=1):
                for ln in page.extract_text_lines():
                    lines.append(Line(text=ln["text"], page=n,
                                      bbox=(round(ln["x0"], 2), round(ln["top"], 2),
                                            round(ln["x1"], 2), round(ln["bottom"], 2))))
    except Exception as e:  # unreadable or not a PDF
        raise ExtractionError(f"could not read the PDF ({type(e).__name__})") from e
    if sum(len(ln.text) for ln in lines) < MIN_TEXT_CHARS:
        raise NoTextLayer("the PDF has no usable text layer (scanned? try the OCR provider)")
    return lines


class TextLayerProvider:
    name = "text_layer"

    def extract(self, path: Path) -> ExtractedDocument:
        return parse_lines(path.stem, read_text_lines(path), self.name)
