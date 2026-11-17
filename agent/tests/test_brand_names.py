"""No fictional-company brand name from the blocklist appears in the source, and
no name or initials of the finance skeleton this demo started from survive."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIPPED_DIRS = {".venv", "node_modules", "__pycache__", ".next", ".git", ".pytest_cache"}
SUFFIXES = {".ts", ".tsx", ".js", ".mjs", ".py", ".json", ".css", ".svg"}
BRANDS = [
    "Stark", "Wayne", "Umbrella", "Acme", "Globex", "Initech",
    "Cyberdyne", "Soylent", "Massive Dynamic",
    "Larkspur", "FinanceOS",
]
# Short enough to sit inside an ordinary identifier, so matched as whole words.
WHOLE_WORD_BRANDS = ["Atai"]
# The file that spells the list out is not scanned for it.
LIST_FILES = {Path(__file__).resolve()}


def _sources():
    for top in ("src", "agent", "e2e"):
        for path in (ROOT / top).rglob("*"):
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            if SKIPPED_DIRS & set(path.parts) or path.resolve() in LIST_FILES:
                continue
            yield path


def _hits(pattern: re.Pattern[str]) -> list[str]:
    return [
        f"{p.relative_to(ROOT)}: {m.group(0)}"
        for p in _sources()
        for m in pattern.finditer(p.read_text(encoding="utf-8", errors="ignore"))
    ]


def test_no_blocklisted_brand_in_source():
    parts = [re.escape(b) for b in BRANDS] + [rf"\b{re.escape(b)}\b" for b in WHOLE_WORD_BRANDS]
    assert _hits(re.compile("|".join(parts), re.IGNORECASE)) == []


def test_no_user_initials_of_the_skeleton_in_source():
    assert _hits(re.compile(r"\bJD\b")) == []
