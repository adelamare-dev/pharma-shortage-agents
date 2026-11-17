"""Small builders for in-memory snapshots used by the pure-code tests."""

from __future__ import annotations

from datetime import date

from bdpm import CompoRow, DispoRow, GenerRow, Specialty
from snapshot import Snapshot


def dispo(
    cis: str,
    status: int,
    cip13: str | None = None,
    start: date = date(2026, 1, 1),
    updated: date = date(2026, 1, 1),
    synthetic: bool = False,
) -> DispoRow:
    return DispoRow(
        cis=cis,
        cip13=cip13,
        status=status,
        label=f"status {status}",
        start=start,
        updated=updated,
        back=None,
        ansm_url=f"https://ansm.example/{cis}",
        synthetic=synthetic,
    )


def sa(cis: str, code: str, dosage: str = "500 mg", reference: str = "un comprime") -> CompoRow:
    return CompoRow(
        cis=cis,
        form="comprime",
        substance_code=code,
        substance=code.upper(),
        dosage=dosage,
        nature="SA",
        reference=reference,
    )


def spec(cis: str, name: str, holder: str, form: str = "comprime pellicule") -> Specialty:
    return Specialty(cis=cis, name=name, form=form, holder=holder)


def snap(
    dispo_rows: list[DispoRow] | None = None,
    compo: list[CompoRow] | None = None,
    specialties: list[Specialty] | None = None,
    gener: list[GenerRow] | None = None,
    mitm: frozenset[str] = frozenset(),
) -> Snapshot:
    return Snapshot(
        date=date(2026, 11, 17),
        source_updated=None,
        dispo=dispo_rows or [],
        compo=compo or [],
        gener=gener or [],
        specialties={s.cis: s for s in specialties or []},
        mitm=mitm,
    )
