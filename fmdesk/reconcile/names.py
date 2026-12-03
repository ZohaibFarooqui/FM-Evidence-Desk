"""Deterministic name normalisation and matching (payer names and account holders)."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

LEGAL_SUFFIXES = {"LTD", "LIMITED", "PLC", "LLP", "LLC", "INC", "CO"}
PAYMENT_PREFIXES = {"BGC", "FPI", "FPO", "FP", "BACS", "CHAPS", "DD", "CR", "CREDIT", "FASTER", "PAYMENT"}
PAYMENT_NOISE = {"SALARY", "WAGES", "PAYROLL", "PAY", "REF"}
TITLES = {"MR", "MRS", "MS", "MISS", "MX", "DR"}


def _tokens(s: str) -> list[str]:
    return re.sub(r"[^A-Z0-9 ]", " ", s.upper().replace("&", " AND ")).split()


def normalise_payer(s: str) -> str:
    toks = _tokens(s)
    while toks and toks[0] in PAYMENT_PREFIXES:
        toks.pop(0)
    toks = [t for t in toks if t not in PAYMENT_NOISE]
    while toks and toks[-1] in LEGAL_SUFFIXES:
        toks.pop()
    return " ".join(toks)


def name_similarity(description: str, employer: str, min_truncation_chars: int = 6) -> float:
    """1.0 for equal names, 0.95 for a credible truncation (a prefix of at least
    `min_truncation_chars`), otherwise a character-similarity ratio."""
    a, b = normalise_payer(description), normalise_payer(employer)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    short, long_ = sorted((a, b), key=len)
    if len(short) >= min_truncation_chars and long_.startswith(short):
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


def _person_tokens(s: str) -> list[str]:
    if "," in s:  # "Surname, Forename"
        sur, _, fore = s.partition(",")
        s = f"{fore} {sur}"
    return [t for t in _tokens(s) if t not in TITLES]


def person_matches(a: str, b: str) -> bool:
    """Same surname and same first initial (so 'Mr A Testerson' matches 'Alex Testerson')."""
    ta, tb = _person_tokens(a), _person_tokens(b)
    if not ta or not tb:
        return False
    return ta[-1] == tb[-1] and ta[0][0] == tb[0][0]
