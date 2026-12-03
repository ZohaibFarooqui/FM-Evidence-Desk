"""Helpers for the guardrail tests (scanners kept separate so they can be tested themselves)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Output-state wording the product must never use (CLAUDE.md section 3 rule 5).
BANNED_PHRASES = [
    "requirement met",
    "requirement is met",
    "approved",
    "compliant",
    "eligible",
    "likely to succeed",
    "will succeed",
    "you qualify",
]
LLM_MODULES = ["anthropic", "openai", "langchain", "google.generativeai", "ollama", "mistralai"]
IMAGE_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".heic"}


def scan_text_for_banned(text: str) -> list[str]:
    low = text.lower()
    return [p for p in BANNED_PHRASES if p in low]


def scan_tree_for_banned(paths: list[Path]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for base in paths:
        files = [base] if base.is_file() else [
            f for f in base.rglob("*") if f.suffix in {".py", ".yaml", ".yml", ".md", ".txt", ".html"}
        ]
        for f in files:
            if "__pycache__" in f.parts:
                continue
            for phrase in scan_text_for_banned(f.read_text(encoding="utf-8")):
                hits.append((str(f.relative_to(ROOT)), phrase))
    return hits


def imported_modules(source: str) -> set[str]:
    mods: set[str] = set()
    for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", source, re.M):
        mods.add(m.group(1) or m.group(2))
    return mods


def llm_imports_in(folder: Path) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for f in folder.rglob("*.py"):
        for mod in imported_modules(f.read_text(encoding="utf-8")):
            if any(mod == m or mod.startswith(m + ".") for m in LLM_MODULES) or ".extraction" in mod:
                out.append((str(f.relative_to(ROOT)), mod))
    return out


def tracked_files() -> list[str]:
    res = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return [line for line in res.stdout.splitlines() if line]


def bad_tracked(files: list[str]) -> list[str]:
    bad = []
    for f in files:
        p = Path(f)
        if p.name.startswith(".env") and p.name != ".env.example":
            bad.append(f)
        elif p.suffix.lower() in IMAGE_SUFFIXES and not f.startswith("data/synthetic/"):
            bad.append(f)
    return bad
