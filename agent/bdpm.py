"""Readers for the BDPM open-data files (Licence Ouverte / Etalab).

The files are cp1252, tab-separated, with CRLF line endings. Readers only
decode and split; they never modify the source files.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

ENCODING = "cp1252"


@dataclass(frozen=True)
class DispoRow:
    """One line of `CIS_CIP_Dispo_Spec.txt` (availability status of a presentation)."""

    cis: str
    cip13: str | None
    status: int
    label: str
    start: date
    updated: date
    back: date | None
    ansm_url: str
    synthetic: bool = False


@dataclass(frozen=True)
class CompoRow:
    """One line of `CIS_COMPO_bdpm.txt`; `nature` is `SA` (active substance) or `FT` (therapeutic fraction)."""

    cis: str
    form: str
    substance_code: str
    substance: str
    dosage: str
    nature: str
    reference: str = ""


@dataclass(frozen=True)
class GenerRow:
    """One line of `CIS_GENER_bdpm.txt` (generic group membership)."""

    group_id: str
    group_label: str
    cis: str
    kind: int


@dataclass(frozen=True)
class Specialty:
    """Name, form and holder of a specialty, from `CIS_bdpm.txt`."""

    cis: str
    name: str
    form: str
    holder: str


def read_rows(path: Path, min_cols: int) -> list[list[str]]:
    """Return the tab-split rows of a BDPM file.

    Blank lines are skipped; fields are returned as written (trailing empty
    columns kept). A row with fewer than `min_cols` columns raises `ValueError`
    naming the file and the 1-based line number.
    """
    text = Path(path).read_bytes().decode(ENCODING)
    rows: list[list[str]] = []
    for lineno, line in enumerate(text.split("\n"), start=1):
        line = line.rstrip("\r")
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) < min_cols:
            raise ValueError(f"{Path(path).name}:{lineno}: expected {min_cols} columns, got {len(cols)}")
        rows.append(cols)
    return rows


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%d/%m/%Y").date()


def _parse_optional_date(value: str) -> date | None:
    return _parse_date(value) if value else None


def dispo_from_cols(cols: list[str], synthetic: bool = False) -> DispoRow:
    """Build a `DispoRow` from an 8-column row, stripping each field."""
    c = [x.strip() for x in cols]
    return DispoRow(
        cis=c[0],
        cip13=c[1] or None,
        status=int(c[2]),
        label=c[3],
        start=_parse_date(c[4]),
        updated=_parse_date(c[5]),
        back=_parse_optional_date(c[6]),
        ansm_url=c[7],
        synthetic=synthetic,
    )


def load_dispo(path: Path) -> list[DispoRow]:
    return [dispo_from_cols(cols) for cols in read_rows(path, 8)]


def load_compo(path: Path) -> list[CompoRow]:
    rows = []
    for cols in read_rows(path, 8):
        c = [x.strip() for x in cols]
        rows.append(CompoRow(cis=c[0], form=c[1], substance_code=c[2], substance=c[3], dosage=c[4], nature=c[6], reference=c[5]))
    return rows


def load_gener(path: Path) -> list[GenerRow]:
    rows = []
    for cols in read_rows(path, 5):
        c = [x.strip() for x in cols]
        rows.append(GenerRow(group_id=c[0], group_label=c[1], cis=c[2], kind=int(c[3])))
    return rows


def load_specialties(path: Path) -> dict[str, Specialty]:
    out: dict[str, Specialty] = {}
    for cols in read_rows(path, 12):
        c = [x.strip() for x in cols]
        out[c[0]] = Specialty(cis=c[0], name=c[1], form=c[2], holder=c[10])
    return out


def load_mitm(path: Path) -> frozenset[str]:
    """CIS codes of the MITM list (first column only)."""
    return frozenset(cols[0].strip() for cols in read_rows(path, 1))
