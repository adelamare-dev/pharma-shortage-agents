"""Rule that decides whether a figure or an identifier written by the assistant is real.

A figure is a dollar amount, a percentage or a count of entities. It is
admitted when it equals a number the tools returned this turn, a number of the
store snapshot or a number the user typed, allowing for display rounding.

An identifier is a CIS (8 digits) or a CIP13 (13 digits). It is admitted only
when it appears verbatim in a tool text of the turn or in the user's message;
it is bounded only by other digits (`CIS12345678` is the CIS 12345678), and it
is never judged as a plain count.

This module is the only place the rule lives; `tests/data/figure_cases.json` is
its case set. Values are compared in absolute terms: a sign never makes a
figure wrong.
"""

from __future__ import annotations

import re
from typing import Literal, NamedTuple

MARK_OPEN = "⟦unverified:"
MARK_CLOSE = "⟧"

CORRECTION = (
    "The figures {raws} are not as the tools returned them. Write each figure exactly as a "
    "tool returned it, with no rounding of your own, or leave it out (or say the data is "
    "not available). Write the reply for the user as if it were the first one: do not "
    "mention this check, and do not apologise or acknowledge a correction."
)

_SCALES = {
    "k": 1e3,
    "thousand": 1e3,
    "m": 1e6,
    "million": 1e6,
    "b": 1e9,
    "billion": 1e9,
}
_TOLERANCE = 1e-9
_CENT = 0.005

_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"
_MARK_RE = re.compile(re.escape(MARK_OPEN) + r"[^" + MARK_CLOSE + r"]*" + MARK_CLOSE)
_ENTITY = r"(?:employee|bill|invoice|client|customer|supplier|item)s?"
_CURRENCY = r"(?:USD|dollars?)"
# A scaled number followed by an entity ("2 million customers") is a count,
# not money; one adjective may sit between the number and the entity.
_ENTITY_AHEAD = r"(?!\s+(?:[A-Za-z]+\s+)?" + _ENTITY + r"\b)"
_MONEY_RE = re.compile(
    r"(?:(?:\$|USD\s?)\s?(?P<n1>" + _NUMBER + r")(?:\s?(?P<s1>thousand|million|billion|[KMB])\b)?"
    r"|(?<![\w.,$])(?P<n2>" + _NUMBER + r")\s?"
    r"(?:(?P<s2>thousand|million|billion)\b" + _ENTITY_AHEAD + r"(?:\s" + _CURRENCY + r"\b)?"
    r"|" + _CURRENCY + r"\b))",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(r"(?<![\w.,])(" + _NUMBER + r")(?:\s?%|\s(?:percent)\b)", re.IGNORECASE)
_COUNT_RE = re.compile(
    r"(?<![\w.,$])(?P<n>" + _NUMBER + r")(?:\s(?P<s>thousand|million|billion))?"
    r"\s+(?:[A-Za-z]+\s+)?" + _ENTITY + r"\b",
    re.IGNORECASE,
)
# Only another digit bounds an identifier: "CIS12345678" is the CIS 12345678,
# never a token to skip. `\d` (not `[0-9]`, unlike frontend_tools.CIS_RE) is on
# purpose: an identifier written in another script is detected, then refused.
_CIS_RE = re.compile(r"(?<!\d)\d{8}(?!\d)")
# Same bounds as `_CIS_RE`, same reason for `\d`.
_CIP13_RE = re.compile(r"(?<!\d)\d{13}(?!\d)")
_ANY_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")

FigureKind = Literal["money", "percent", "count", "cis", "cip13"]
_ID_PATTERNS: tuple[tuple[FigureKind, re.Pattern[str]], ...] = (("cis", _CIS_RE), ("cip13", _CIP13_RE))


class Figure(NamedTuple):
    raw: str
    kind: FigureKind
    value: float


def _to_float(digits: str) -> float:
    return float(digits.replace(",", ""))


def _blank_marks(text: str) -> str:
    """Hide the content of existing marks, keeping every offset."""
    return _MARK_RE.sub(lambda m: " " * len(m.group(0)), text)


def _widen(text: str, start: int, end: int) -> tuple[int, int]:
    """Include a leading minus or a surrounding pair of parentheses."""
    if start > 0 and text[start - 1] == "-" and (start == 1 or text[start - 2].isspace() or text[start - 2] == "("):
        return start - 1, end
    if start > 0 and text[start - 1] == "(" and text[end : end + 1] == ")":
        return start - 1, end + 1
    return start, end


def _scan(text: str) -> list[tuple[int, int, Figure]]:
    hidden = _blank_marks(text)
    found: list[tuple[int, int, Figure]] = []
    id_starts: set[int] = set()
    for kind, pattern in _ID_PATTERNS:
        for m in pattern.finditer(hidden):
            id_starts.add(m.start())
            found.append((m.start(), m.end(), Figure(m.group(0), kind, float(m.group(0)))))
    for m in _MONEY_RE.finditer(hidden):
        digits = m.group("n1") or m.group("n2")
        suffix = m.group("s1") or m.group("s2")
        scale = _SCALES[suffix.lower()] if suffix else 1
        start, end = _widen(hidden, m.start(), m.end())
        found.append((start, end, Figure(text[start:end], "money", round(_to_float(digits) * scale, 6))))
    for m in _PERCENT_RE.finditer(hidden):
        found.append((m.start(), m.end(), Figure(m.group(0), "percent", _to_float(m.group(1)))))
    for m in _COUNT_RE.finditer(hidden):
        if m.start() in id_starts:
            continue
        scale = _SCALES[m.group("s").lower()] if m.group("s") else 1
        found.append((m.start(), m.end(), Figure(m.group(0), "count", round(_to_float(m.group("n")) * scale, 6))))
    found.sort(key=lambda item: item[0])
    return found


def extract_figures(text: str) -> list[Figure]:
    """Amounts, percentages, entity counts and CIS/CIP13 codes of `text`, in reading order."""
    return [fig for _, _, fig in _scan(text)]


def _numbers_in(text: str) -> set[float]:
    values: set[float] = set()
    for m in _ANY_NUMBER_RE.finditer(text):
        token = m.group(0)
        # "1,050,000" is one number: its comma groups are no numbers of their own.
        values.add(_to_float(token))
    return values


def _leaves(node: object) -> set[float]:
    if isinstance(node, bool):
        return set()
    if isinstance(node, (int, float)):
        return {abs(float(node))}
    if isinstance(node, dict):
        return set().union(*(_leaves(v) for v in node.values())) if node else set()
    if isinstance(node, (list, tuple)):
        return set().union(*(_leaves(v) for v in node)) if node else set()
    return set()


def allowed_values(tool_texts: list[str], snapshot: dict, user_text: str) -> set[float]:
    """Every number a figure may legitimately equal this turn."""
    allowed: set[float] = set(_leaves(snapshot))
    for text in (*tool_texts, user_text):
        allowed |= _numbers_in(text or "")
    return {abs(v) for v in allowed}


def allowed_identifiers(tool_texts: list[str], user_text: str) -> set[str]:
    """Every CIS and CIP13 token written in a tool text or in the user's message."""
    found: set[str] = set()
    for text in (*tool_texts, user_text):
        for pattern in (_CIS_RE, _CIP13_RE):
            found.update(m.group(0) for m in pattern.finditer(text or ""))
    return found


def _same(a: float, b: float) -> bool:
    return abs(a - b) < _TOLERANCE


def _decimals(digits: str, minimum: int = 1) -> int:
    """Decimals a figure is written with, at least `minimum`.

    A percentage keeps one decimal at least; a scaled amount may be written
    whole ("$730K", "$1M"), so it asks for none.
    """
    return max(len(digits.split(".")[1]) if "." in digits else 0, minimum)


def _within(value: float, written: float, decimals: int) -> bool:
    """Whether `value`, displayed with `decimals` decimals, may read `written`.

    One rule for both languages: no rounding function is involved, so exact
    halves behave the same everywhere.
    """
    return abs(value - written) <= 0.5 * 10**-decimals + _TOLERANCE


def _money_allowed(fig: Figure, allowed: set[float]) -> bool:
    if any(abs(fig.value - v) < _CENT for v in allowed):
        return True
    m = _MONEY_RE.fullmatch(fig.raw.strip("-()").strip())
    suffix = m and (m.group("s1") or m.group("s2"))
    if not m or not suffix:
        return False
    scale = _SCALES[suffix.lower()]
    digits = m.group("n1") or m.group("n2")
    written = _to_float(digits)
    return any(_within(v / scale, written, _decimals(digits, 0)) for v in allowed)


def _money_window(fig: Figure) -> float | None:
    """Half-width of the range of amounts a refused money figure may be a rounding of.

    An unscaled whole amount covers its trailing zeros ("$730,000": 5,000;
    "$579,000": 500). A scaled amount ("$58.3K") has no hint: its display window
    is the one `_money_allowed` already admits, so a refused one matches no tool
    value. An amount with neither says nothing about what it rounds.
    """
    m = _MONEY_RE.fullmatch(fig.raw.strip("-()").strip())
    if not m:
        return None
    digits = m.group("n1") or m.group("n2")
    suffix = m.group("s1") or m.group("s2")
    if suffix or "." in digits:
        return None
    zeros = len(digits.replace(",", "")) - len(digits.replace(",", "").rstrip("0"))
    return 0.5 * 10**zeros if zeros else None


def rounding_hints(figs: list[Figure], tool_texts: list[str]) -> list[tuple[str, float]]:
    """Pairs (written figure, tool value) for refused amounts that round one tool value.

    Only the tool texts of the turn are looked at, and a figure is paired only
    when exactly one distinct value lies in its window: a hint that named the
    wrong quantity would let a wrong figure through.
    """
    values: set[float] = set()
    for text in tool_texts:
        values |= {abs(v) for v in _numbers_in(text or "")}
    hints: list[tuple[str, float]] = []
    for fig in figs:
        if fig.kind != "money":
            continue
        half = _money_window(fig)
        if half is None:
            continue
        near = {v for v in values if abs(v - abs(fig.value)) <= half + _TOLERANCE}
        if len(near) == 1 and all(raw != fig.raw for raw, _ in hints):
            hints.append((fig.raw, near.pop()))
    return hints


def format_usd(value: float) -> str:
    """A tool value as an amount: thousands commas, cents only when not whole."""
    return f"${value:,.0f}" if abs(value - round(value)) < _CENT else f"${value:,.2f}"


def correction_with_hints(raws: str, hints: list[tuple[str, float]]) -> str:
    """The correction for `raws`, naming the tool value each hinted figure rounds."""
    text = CORRECTION.format(raws=raws)
    if not hints:
        return text
    pairs = "; ".join(f"the tools returned {format_usd(v)} where you wrote {raw}" for raw, v in hints)
    return f"{text} {pairs[0].upper()}{pairs[1:]}."


def is_allowed(fig: Figure, allowed: set[float], identifiers: set[str] | frozenset[str] = frozenset()) -> bool:
    """Whether `fig` equals an allowed value (allowing for display rounding) or a known identifier."""
    if fig.kind in ("cis", "cip13"):
        return fig.raw in identifiers
    if fig.kind == "money":
        return _money_allowed(fig, allowed)
    if fig.kind == "percent":
        digits = re.match(r"[\d,.]+", fig.raw)
        decimals = _decimals(digits.group(0)) if digits else 1
        return any(
            _within(v, fig.value, decimals) or (v <= 1 and _within(v * 100, fig.value, decimals))
            for v in allowed
        )
    return any(_same(v, fig.value) for v in allowed)


def unverified(
    text: str, allowed: set[float], identifiers: set[str] | frozenset[str] = frozenset()
) -> list[Figure]:
    """The figures and identifiers of `text` that nothing backs."""
    return [fig for fig in extract_figures(text) if not is_allowed(fig, allowed, identifiers)]


def mark(text: str, figs: list[Figure]) -> str:
    """Wrap each of the given figures in `⟦unverified:…⟧`, leaving the rest as is."""
    raws = {fig.raw for fig in figs}
    out: list[str] = []
    cursor = 0
    for start, end, fig in _scan(text):
        if fig.raw in raws and start >= cursor:
            out.append(text[cursor:start])
            out.append(f"{MARK_OPEN}{fig.raw}{MARK_CLOSE}")
            cursor = end
    out.append(text[cursor:])
    return "".join(out)


def provenance(text: str, sources: list[tuple[str, str]]) -> list[dict[str, str]]:
    """Which source text holds each CIS or CIP13 of `text`.

    Only identifiers are traced: an identifier written verbatim in a tool text
    comes from it, while a percentage, an amount or a count that merely equals a
    tool number proves nothing about where it came from. Marked identifiers are
    skipped, like everywhere else. An identifier takes the first `(name, text)`
    source that holds it; one no source holds is left out, and each distinct
    written form appears once, in reading order.
    """
    admitting = [(name, allowed_values([body], {}, ""), allowed_identifiers([body], "")) for name, body in sources]
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for fig in extract_figures(text):
        if fig.kind not in ("cis", "cip13"):
            continue
        if fig.raw in seen:
            continue
        seen.add(fig.raw)
        for name, values, identifiers in admitting:
            if is_allowed(fig, values, identifiers):
                found.append({"raw": fig.raw, "source": name})
                break
    return found
