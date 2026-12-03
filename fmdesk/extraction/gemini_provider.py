"""Google Gemini vision provider (free tier). OFF by default: runs only when GEMINI_API_KEY is set.
Model is configurable (FMDESK_GEMINI_MODEL). Uses the REST API directly; JSON output is requested."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

from fmdesk.extraction.llm_common import SYSTEM, document_from_payload, guard_file, user_prompt
from fmdesk.extraction.types import ExtractedDocument, ExtractionError

KEY_ENV = "GEMINI_API_KEY"
MODEL_ENV = "FMDESK_GEMINI_MODEL"
DEFAULT_MODEL = "gemini-2.5-flash"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

Post = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def is_enabled() -> bool:
    return bool(os.environ.get(KEY_ENV))


def _httpx_post(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    import httpx

    r = httpx.post(url, headers=headers, json=body, timeout=120)
    r.raise_for_status()
    return r.json()  # type: ignore[no-any-return]


class GeminiProvider:
    name = "gemini"

    def __init__(self, post: Post | None = None, model: str | None = None):
        self.model = model or os.environ.get(MODEL_ENV) or DEFAULT_MODEL
        self._post = post

    def extract(self, path: Path) -> ExtractedDocument:
        key = os.environ.get(KEY_ENV)
        if not key and self._post is None:
            raise ExtractionError(f"the Gemini provider is off: set {KEY_ENV} to enable it")
        mime, b64 = guard_file(path)
        body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "user", "parts": [
                    {"inline_data": {"mime_type": mime, "data": b64}}, {"text": user_prompt()}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
        try:
            resp = (self._post or _httpx_post)(URL.format(model=self.model),
                                               {"x-goog-api-key": key or ""}, body)
            payload = json.loads(resp["candidates"][0]["content"]["parts"][0]["text"])
        except ExtractionError:
            raise
        except Exception as e:
            raise ExtractionError(f"the Gemini call failed ({type(e).__name__})") from e
        return document_from_payload(path.stem, payload, self.name)
