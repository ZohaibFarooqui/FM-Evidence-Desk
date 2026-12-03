"""Anthropic Claude vision provider. OFF by default: runs only when ANTHROPIC_API_KEY is set.
Model is configurable (FMDESK_ANTHROPIC_MODEL). Structured output is forced through a tool schema."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fmdesk.extraction.llm_common import (
    SCHEMA, SYSTEM, document_from_payload, guard_file, user_prompt)
from fmdesk.extraction.types import ExtractedDocument, ExtractionError

KEY_ENV = "ANTHROPIC_API_KEY"
MODEL_ENV = "FMDESK_ANTHROPIC_MODEL"
DEFAULT_MODEL = "claude-sonnet-5-5"
TOOL = {"name": "record_extraction",
        "description": "Record the fields read from the document.", "input_schema": SCHEMA}


def is_enabled() -> bool:
    return bool(os.environ.get(KEY_ENV))


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: Any = None, model: str | None = None):
        self.model = model or os.environ.get(MODEL_ENV) or DEFAULT_MODEL
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            if not is_enabled():
                raise ExtractionError(f"the Anthropic provider is off: set {KEY_ENV} to enable it")
            import anthropic  # lazy: never imported unless enabled

            self._client = anthropic.Anthropic()
        return self._client

    def extract(self, path: Path) -> ExtractedDocument:
        client = self._get_client()
        mime, b64 = guard_file(path)
        kind = "document" if mime == "application/pdf" else "image"
        content = [{"type": kind, "source": {"type": "base64", "media_type": mime, "data": b64}},
                   {"type": "text", "text": user_prompt()}]
        try:
            msg = client.messages.create(
                model=self.model, max_tokens=8192, system=SYSTEM, tools=[TOOL],
                tool_choice={"type": "tool", "name": TOOL["name"]},
                messages=[{"role": "user", "content": content}])
        except Exception as e:
            raise ExtractionError(f"the Anthropic call failed ({type(e).__name__})") from e
        for block in msg.content:
            if getattr(block, "type", None) == "tool_use":
                return document_from_payload(path.stem, dict(block.input), self.name)
        raise ExtractionError("the model returned no structured output")
