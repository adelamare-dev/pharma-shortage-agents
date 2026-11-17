from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pytest

from bdpm import load_compo, load_dispo, load_gener, load_mitm, load_specialties, read_rows
from snapshot import latest_snapshot_dirs, load_snapshot

DATA = Path(__file__).parent / "data" / "bdpm"


def test_reads_cp1252_accents():
    rows = load_compo(DATA / "CIS_COMPO_bdpm.txt")
    assert rows[0].substance == "SULFATE D'HYDROXYCHLOROQUINE"
    assert rows[2].substance == "PARACÉTAMOL"
    assert rows[1].nature == "FT"


def test_skips_blank_lines(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"a\tb\r\n\r\n\r\nc\td\r\n")
    assert read_rows(path, 2) == [["a", "b"], ["c", "d"]]


def test_keeps_trailing_empty_columns(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"a\t\t\r\n")
    assert read_rows(path, 3) == [["a", "", ""]]


def test_short_line_names_file_and_line(tmp_path):
    path = tmp_path / "CIS_COMPO_bdpm.txt"
    path.write_bytes(b"1\t2\t3\t4\t5\t6\t7\t8\r\n\r\n1\t2\r\n")
    with pytest.raises(ValueError, match=r"CIS_COMPO_bdpm.txt:3"):
        load_compo(path)


def test_dispo_empty_cip13_is_none():
    rows = load_dispo(DATA / "CIS_CIP_Dispo_Spec.txt")
    assert rows[0].cip13 == "3400930000011"
    assert rows[1].cip13 is None
    assert rows[1].back is None
    assert rows[0].back == date(2026, 11, 20)
    assert rows[0].start == date(2026, 11, 10)
    assert rows[0].status == 1


def test_other_loaders():
    assert load_gener(DATA / "CIS_GENER_bdpm.txt")[1].kind == 1
    specs = load_specialties(DATA / "CIS_bdpm.txt")
    assert specs["60000001"].holder == "SANOFI WINTHROP INDUSTRIE"
    assert specs["60000002"].form == "comprimé"
    assert load_mitm(DATA / "CIS_MITM.txt") == frozenset({"60000001", "60000002"})


def test_load_snapshot_merges_synthetic_rows(tmp_path):
    snap_dir = tmp_path / "2026-11-17"
    shutil.copytree(DATA, snap_dir)
    snap = load_snapshot(snap_dir)
    assert snap.date == date(2026, 11, 17)
    assert snap.source_updated == date(2026, 11, 3)
    assert [r.synthetic for r in snap.dispo] == [False, False, True]
    assert snap.dispo[2].label == "Rupture synthétique"


def test_load_snapshot_without_synthetic_file(tmp_path):
    snap_dir = tmp_path / "2026-11-17"
    shutil.copytree(DATA, snap_dir)
    (snap_dir / "synthetic_dispo.tsv").unlink()
    assert not any(r.synthetic for r in load_snapshot(snap_dir).dispo)


def test_latest_snapshot_dirs_orders_and_filters(tmp_path):
    for name in ("2026-11-03", "2026-11-17", "notes", "2026-13-99"):
        (tmp_path / name).mkdir()
    (tmp_path / "2026-12-01").write_text("file, not a dir")
    assert [p.name for p in latest_snapshot_dirs(tmp_path)] == ["2026-11-17", "2026-11-03"]
    assert latest_snapshot_dirs(tmp_path / "missing") == []
