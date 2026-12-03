"""Default pipeline: text layer for text PDFs, local OCR fallback for scans and images."""
from __future__ import annotations

from pathlib import Path

from fmdesk.extraction.ocr import OcrProvider
from fmdesk.extraction.text_layer import NoTextLayer, TextLayerProvider
from fmdesk.extraction.types import IMAGE_SUFFIXES, ExtractedDocument, ExtractionError


class AutoProvider:
    name = "auto"

    def __init__(self) -> None:
        self.text = TextLayerProvider()
        self.ocr = OcrProvider()

    def extract(self, path: Path) -> ExtractedDocument:
        if path.suffix.lower() in IMAGE_SUFFIXES:
            return self.ocr.extract(path)
        if path.suffix.lower() != ".pdf":
            raise ExtractionError("unsupported file type (use PDF, PNG, JPG or TIFF)")
        try:
            return self.text.extract(path)
        except NoTextLayer:
            return self.ocr.extract(path)
