"""Dated snapshots of the BDPM files, plus optional synthetic availability rows."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from bdpm import (
    CompoRow,
    DispoRow,
    GenerRow,
    Specialty,
    dispo_from_cols,
    load_compo,
    load_dispo,
    load_gener,
    load_mitm,
    load_specialties,
)

SYNTHETIC_FILE = "synthetic_dispo.tsv"


# Identity hash and equality: per-snapshot indexes are cached on the object, so
# a Snapshot must never be compared (or hashed) by value.
@dataclass(frozen=True, eq=False)
class Snapshot:
    date: date
    source_updated: date | None
    dispo: list[DispoRow]
    compo: list[CompoRow]
    gener: list[GenerRow]
    specialties: dict[str, Specialty]
    mitm: frozenset[str]

    @property
    def published(self) -> date:
        """The BDPM publication date, else the collection date."""
        return self.source_updated or self.date


def _iso(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def load_snapshot(directory: Path) -> Snapshot:
    """Load a snapshot directory; real files are only read, never modified.

    `synthetic_dispo.tsv` (UTF-8, 8 columns), when present, is appended to the
    availability rows with `synthetic=True`.
    """
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    dispo = load_dispo(directory / "CIS_CIP_Dispo_Spec.txt")
    synthetic = directory / SYNTHETIC_FILE
    if synthetic.exists():
        for line in synthetic.read_text(encoding="utf-8").splitlines():
            if line.strip():
                dispo.append(dispo_from_cols(line.split("\t"), synthetic=True))
    return Snapshot(
        date=date.fromisoformat(manifest["snapshotDate"]),
        source_updated=_iso(manifest.get("sourceUpdated")),
        dispo=dispo,
        compo=load_compo(directory / "CIS_COMPO_bdpm.txt"),
        gener=load_gener(directory / "CIS_GENER_bdpm.txt"),
        specialties=load_specialties(directory / "CIS_bdpm.txt"),
        mitm=load_mitm(directory / "CIS_MITM.txt"),
    )


def latest_snapshot_dirs(root: Path) -> list[Path]:
    """Dated sub-directories (`YYYY-MM-DD`) of `root`, newest first; `[]` if `root` is missing."""
    root = Path(root)
    if not root.is_dir():
        return []
    dated = []
    for child in root.iterdir():
        if not child.is_dir():
            continue
        try:
            datetime.strptime(child.name, "%Y-%m-%d")
        except ValueError:
            continue
        dated.append(child)
    return sorted(dated, key=lambda p: p.name, reverse=True)
