from __future__ import annotations

from fmdesk.extraction.types import ExtractionError, ExtractionProvider

PROVIDERS = ["auto", "text", "ocr", "fake", "anthropic", "gemini"]


def get_provider(name: str) -> ExtractionProvider:
    """auto = text layer for text PDFs, local OCR for scans and images (free, offline)."""
    if name == "fake":
        from fmdesk.extraction.fake import FakeProvider
        return FakeProvider()
    if name == "text":
        from fmdesk.extraction.text_layer import TextLayerProvider
        return TextLayerProvider()
    if name == "ocr":
        from fmdesk.extraction.ocr import OcrProvider
        return OcrProvider()
    if name == "auto":
        from fmdesk.extraction.auto import AutoProvider
        return AutoProvider()
    if name == "anthropic":
        from fmdesk.extraction.anthropic_provider import AnthropicProvider, is_enabled
        if not is_enabled():
            raise ExtractionError("the Anthropic provider is off: set ANTHROPIC_API_KEY to enable it")
        return AnthropicProvider()
    if name == "gemini":
        from fmdesk.extraction.gemini_provider import GeminiProvider, is_enabled
        if not is_enabled():
            raise ExtractionError("the Gemini provider is off: set GEMINI_API_KEY to enable it")
        return GeminiProvider()
    raise ExtractionError(f"unknown provider '{name}' (choose from {', '.join(PROVIDERS)})")
