"""Rule that decides whether a figure or an identifier written by the assistant is real.

A figure is an amount (dollars or euros), a percentage (decimal point or
comma) or a count of entities. It is
admitted when it is written exactly as in a tool text of the turn, equals a
number the user typed or the store snapshot holds (allowing for display
rounding), or (counts of alternatives only) a count the code makes; a number of a tool text
alone admits nothing, since a date, a status code or a strength would otherwise
back any figure that happens to share its value.

An identifier is a CIS (8 digits), a CIP13 (13 digits) or any other run of 9
digits or more, which looks like one. It is admitted only
when it appears verbatim in a tool text of the turn or in the user's message;
it is bounded only by other digits (`CIS12345678` is the CIS 12345678), and it
is never judged as a plain count.

This module is the only place the rule lives; `tests/data/figure_cases.json` is
its case set. Values are compared in absolute terms: a sign never makes a
figure wrong.
"""

from __future__ import annotations

import json
import re
from collections import Counter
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
# "12,5" is a decimal comma (French writing); a comma followed by three digits
# stays a thousands separator.
_DECIMAL_COMMA = r"\d+,\d{1,2}(?!\d)"
_MARK_RE = re.compile(re.escape(MARK_OPEN) + r"[^" + MARK_CLOSE + r"]*" + MARK_CLOSE)
# The finance words are kept on purpose: they cost nothing, and a figure the
# model writes in them is marked.
_ENTITY = (
    r"(?:(?:employee|bill|invoice|client|customer|supplier|item"
    r"|alternative|presentation|pack|unit|holder|patient)s?|box(?:es)?|pharmac(?:y|ies))"
)
_CURRENCY = r"(?:USD|dollars?|euros?|EUR)"
# One adjective may sit between a number and its entity, hyphenated words
# included ("4 same-substance alternatives").
_ADJECTIVE = r"(?:[A-Za-z][A-Za-z-]*\s+)?"
# A scaled number followed by an entity ("2 million customers") is a count,
# not money.
_ENTITY_AHEAD = r"(?!\s+" + _ADJECTIVE + _ENTITY + r"\b)"
_AMOUNT = r"(?:" + _DECIMAL_COMMA + r"|" + _NUMBER + r")"
_MONEY_RE = re.compile(
    r"(?:(?:\$|€|\bUSD|\bEUR)\s?(?P<n1>" + _AMOUNT + r")(?:\s?(?P<s1>thousand|million|billion|[KMB])\b)?"
    r"|(?<![\w.,$])(?P<n2>" + _AMOUNT + r")\s?"
    r"(?:(?P<s2>thousand|million|billion)\b" + _ENTITY_AHEAD + r"(?:\s" + _CURRENCY + r"\b)?"
    r"|" + _CURRENCY + r"\b|€))",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(
    r"(?<![\w.,])(" + _DECIMAL_COMMA + r"|" + _NUMBER + r")(?:\s?%|\s(?:percent)\b)", re.IGNORECASE
)
_COUNT_RE = re.compile(
    r"(?<![\w.,$])(?P<n>" + _NUMBER + r")(?:\s(?P<s>thousand|million|billion))?"
    r"\s+" + _ADJECTIVE + _ENTITY + r"\b",
    re.IGNORECASE,
)
# The code counts alternatives, nothing else: only a count of alternatives may
# equal one of its counts.
_CODE_COUNTED_RE = re.compile(r"alternatives?$", re.IGNORECASE)
# Only another digit bounds an identifier: "CIS12345678" is the CIS 12345678,
# never a token to skip. `\d` (not `[0-9]`, unlike frontend_tools.CIS_RE) is on
# purpose: an identifier written in another script is detected, then refused.
_CIS_RE = re.compile(r"(?<!\d)\d{8}(?!\d)")
# Same bounds as `_CIS_RE`, same reason for `\d`.
_CIP13_RE = re.compile(r"(?<!\d)\d{13}(?!\d)")
# Any other run of 9 digits or more (9 to 12, or 14 and up) looks like an
# identifier, so it is judged as one (same bounds, same reason for `\d`).
_LONG_ID_RE = re.compile(r"(?<!\d)(?:\d{9,12}|\d{14,})(?!\d)")
_ANY_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|" + _DECIMAL_COMMA + r"|\d+(?:\.\d+)?")

FigureKind = Literal["money", "percent", "count", "cis", "cip13", "long_id"]
_ID_PATTERNS: tuple[tuple[FigureKind, re.Pattern[str]], ...] = (
    ("cis", _CIS_RE),
    ("cip13", _CIP13_RE),
    ("long_id", _LONG_ID_RE),
)
_ID_KINDS = frozenset(kind for kind, _ in _ID_PATTERNS)


class Figure(NamedTuple):
    raw: str
    kind: FigureKind
    value: float


def _to_float(digits: str) -> float:
    if re.fullmatch(_DECIMAL_COMMA, digits):
        return float(digits.replace(",", "."))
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
    """Amounts, percentages, entity counts and identifiers of `text`, in reading order."""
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


class Backing(NamedTuple):
    """What admits a figure this turn.

    `values` are the numbers the user typed and the snapshot holds; `counts`
    are counts the code makes (they admit counts of alternatives only); `quoted` are the tool
    texts, which admit a figure written exactly as they write it;
    `identifiers` are the CIS and CIP13 tokens of the tool texts and the user's
    message.
    """

    values: frozenset[float]
    counts: frozenset[float]
    quoted: tuple[str, ...]
    identifiers: frozenset[str]


def backing(tool_texts: list[str], snapshot: dict, user_text: str) -> Backing:
    """Everything that may back a figure of this turn."""
    values = _leaves(snapshot) | _numbers_in(user_text or "")
    return Backing(
        values=frozenset(values),
        counts=code_counts(tool_texts),
        quoted=tuple(text for text in tool_texts if text),
        identifiers=frozenset(allowed_identifiers(tool_texts, user_text)),
    )


def code_counts(tool_texts: list[str]) -> frozenset[float]:
    """The counts the code makes in a list of alternatives, which a model may cite.

    A tool text that reads as a JSON list of objects that all carry
    `availability` (an empty list included) is such a list: its length and the
    number of items per availability value are counts. Each list counts on its
    own; no other text gives any.
    """
    counts: set[float] = set()
    for text in tool_texts:
        try:
            items = json.loads(text)
        except (TypeError, ValueError):
            continue
        if not isinstance(items, list) or not all(isinstance(i, dict) and "availability" in i for i in items):
            continue
        counts.add(float(len(items)))
        counts.update(float(n) for n in Counter(str(i["availability"]) for i in items).values())
    return frozenset(counts)


def _quoted(raw: str, texts: tuple[str, ...]) -> bool:
    """Whether `raw` is written as is in one of `texts`, as a whole number.

    A digit, or a separator followed by a digit, continues the number: "5 %" is
    not written in "0,5 %", nor "$1" in "$1,092,000" or "$5" in "$5.50".
    """
    pattern = re.compile(r"(?<!\d)(?<!\d[.,])" + re.escape(raw) + r"(?![.,]?\d)")
    return any(pattern.search(text) for text in texts)


def allowed_identifiers(tool_texts: list[str], user_text: str) -> set[str]:
    """Every identifier token (CIS, CIP13, 9 to 12 digits) written in a tool text or in the user's message."""
    found: set[str] = set()
    for text in (*tool_texts, user_text):
        for _, pattern in _ID_PATTERNS:
            found.update(m.group(0) for m in pattern.finditer(text or ""))
    return found


def _same(a: float, b: float) -> bool:
    return abs(a - b) < _TOLERANCE


def _decimals(digits: str, minimum: int = 1) -> int:
    """Decimals a figure is written with, at least `minimum`.

    A percentage keeps one decimal at least; a scaled amount may be written
    whole ("$730K", "$1M"), so it asks for none.
    """
    point = "," if re.fullmatch(_DECIMAL_COMMA, digits) else "."
    return max(len(digits.split(point)[1]) if point in digits else 0, minimum)


def _within(value: float, written: float, decimals: int) -> bool:
    """Whether `value`, displayed with `decimals` decimals, may read `written`.

    One rule for both languages: no rounding function is involved, so exact
    halves behave the same everywhere.
    """
    return abs(value - written) <= 0.5 * 10**-decimals + _TOLERANCE


def _money_allowed(fig: Figure, allowed: frozenset[float]) -> bool:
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


def is_allowed(fig: Figure, b: Backing) -> bool:
    """Whether something of this turn backs `fig`.

    An identifier must be a known one. Any other figure is admitted when a tool
    text writes it as is; otherwise it must equal a value (allowing for display
    rounding) or, for a count of alternatives, a count the code makes.
    """
    if fig.kind in _ID_KINDS:
        return fig.raw in b.identifiers
    if _quoted(fig.raw, b.quoted):
        return True
    if fig.kind == "money":
        return _money_allowed(fig, b.values)
    if fig.kind == "percent":
        digits = re.match(r"[\d,.]+", fig.raw)
        decimals = _decimals(digits.group(0)) if digits else 1
        return any(
            _within(v, fig.value, decimals) or (v <= 1 and _within(v * 100, fig.value, decimals))
            for v in b.values
        )
    counted = b.counts if _CODE_COUNTED_RE.search(fig.raw) else frozenset()
    return any(_same(v, fig.value) for v in b.values | counted)


def unverified(text: str, b: Backing) -> list[Figure]:
    """The figures and identifiers of `text` that nothing backs."""
    return [fig for fig in extract_figures(text) if not is_allowed(fig, b)]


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
    holding = [(name, allowed_identifiers([body], "")) for name, body in sources]
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for fig in extract_figures(text):
        if fig.kind not in ("cis", "cip13"):
            continue
        if fig.raw in seen:
            continue
        seen.add(fig.raw)
        for name, identifiers in holding:
            if fig.raw in identifiers:
                found.append({"raw": fig.raw, "source": name})
                break
    return found
