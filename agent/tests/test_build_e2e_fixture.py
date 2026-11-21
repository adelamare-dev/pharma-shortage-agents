from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.build_e2e_fixture import FILES, build_fixture
from signals import diff
from snapshot import load_snapshot

SEED = "65652406"
SAME_SUBSTANCE = "11111111"
GENERIC_MATE = "33333333"
UNRELATED = "99999999"


def _tsv(*rows: tuple[str, ...]) -> bytes:
    # cp1252 bytes with CRLF, as BDPM ships them.
    return "".join("\t".join(row) + "\r\n" for row in rows).encode("cp1252")


def _write_source(root: Path) -> Path:
    source = root / "source"
    source.mkdir()
    specialty = ("Comprimé é", "form", "voie", "AMM", "t", "d", "", "", "", "", "Holder", "")
    (source / "CIS_bdpm.txt").write_bytes(
        _tsv(*((cis, *specialty) for cis in (SEED, SAME_SUBSTANCE, GENERIC_MATE, UNRELATED)))
    )
    (source / "CIS_COMPO_bdpm.txt").write_bytes(
        _tsv(
            (SEED, "comprimé", "S1", "Substance un", "10 mg", "un comprimé", "SA", "1"),
            (SAME_SUBSTANCE, "comprimé", "S1", "Substance un", "10 mg", "un comprimé", "SA", "1"),
            (GENERIC_MATE, "comprimé", "S5", "Substance cinq", "5 mg", "un comprimé", "SA", "1"),
            (UNRELATED, "comprimé", "S9", "Substance neuf", "1 mg", "un comprimé", "SA", "1"),
        )
    )
    (source / "CIS_GENER_bdpm.txt").write_bytes(
        _tsv(
            ("G1", "Group one", SEED, "0", "1"),
            ("G1", "Group one", GENERIC_MATE, "1", "2"),
            ("G9", "Group nine", UNRELATED, "0", "1"),
        )
    )
    dated = ("01/11/2026", "10/11/2026", "", "https://ansm.example/x")
    (source / "CIS_CIP_Dispo_Spec.txt").write_bytes(
        _tsv(
            (SEED, "3400000000001", "2", "Tension d'approvisionnement é", *dated),
            (SAME_SUBSTANCE, "3400000000002", "2", "Tension d'approvisionnement é", *dated),
            (GENERIC_MATE, "", "3", "Arrêt de commercialisation", *dated),
            (UNRELATED, "3400000000009", "2", "Tension d'approvisionnement", *dated),
        )
    )
    (source / "CIS_MITM.txt").write_bytes(_tsv((SEED, "ATC", "name"), (UNRELATED, "ATC", "name")))
    return source


def _build(root: Path, name: str = "out"):
    source = root / "source"
    if not source.exists():
        _write_source(root)
    cases = root / "cases.json"
    cases.write_bytes(b'{"cases": []}\n')
    out = root / name / "snapshots"
    return out, build_fixture(source, out, cases)


def test_fixture_keeps_seed_and_same_substance_cis_only(tmp_path: Path) -> None:
    out, report = _build(tmp_path)
    # The other seed CIS are kept by definition even when this mini source lacks them.
    assert {SEED, SAME_SUBSTANCE, GENERIC_MATE} <= report.kept_cis
    assert UNRELATED not in report.kept_cis
    for snapshot in out.iterdir():
        for name in FILES:
            assert UNRELATED.encode() not in (snapshot / name).read_bytes()


def test_fixture_reads_the_cis_of_gener_in_its_third_column(tmp_path: Path) -> None:
    out, report = _build(tmp_path)
    assert GENERIC_MATE in report.kept_cis
    gener = (out / "2026-11-17" / "CIS_GENER_bdpm.txt").read_bytes()
    assert b"G1\t" in gener and b"G9\t" not in gener


def test_fixture_preserves_bytes_of_kept_lines(tmp_path: Path) -> None:
    out, _ = _build(tmp_path)
    source = tmp_path / "source"
    for name in FILES:
        source_lines = (source / name).read_bytes().split(b"\n")
        kept_lines = (out / "2026-11-17" / name).read_bytes().split(b"\n")
        assert kept_lines
        assert all(line in source_lines for line in kept_lines)
    bdpm = (out / "2026-11-17" / "CIS_bdpm.txt").read_bytes()
    assert b"\xe9" in bdpm and b"\r\n" in bdpm
    assert b"\n" not in bdpm.replace(b"\r\n", b"")


def test_newer_snapshot_turns_one_tension_into_a_shortage_and_drops_one_line(tmp_path: Path) -> None:
    out, report = _build(tmp_path)
    signals = diff(load_snapshot(out / "2026-11-17"), load_snapshot(out / "2026-11-24"))
    by_key = {(s.cis, s.cip13): s for s in signals}
    assert report.changed == (SAME_SUBSTANCE, "3400000000002")
    assert report.removed == (GENERIC_MATE, None)
    assert by_key[report.changed].kind == "status_change"
    assert by_key[report.changed].status == 1
    assert by_key[report.removed].kind == "removed"
    assert len(signals) == 2


def test_fixture_is_deterministic(tmp_path: Path) -> None:
    first, _ = _build(tmp_path, "first")
    second, _ = _build(tmp_path, "second")
    for date_name in ("2026-11-17", "2026-11-24"):
        for name in (*FILES, "manifest.json"):
            assert (first / date_name / name).read_bytes() == (second / date_name / name).read_bytes()
    assert (first.parent / "cases.json").read_bytes() == b'{"cases": []}\n'


def test_manifests_carry_the_fixed_dates_and_hashes(tmp_path: Path) -> None:
    out, _ = _build(tmp_path)
    expected = {"2026-11-17": "2026-11-03", "2026-11-24": "2026-11-10"}
    for date_name, source_updated in expected.items():
        manifest = json.loads((out / date_name / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["snapshotDate"] == date_name
        assert manifest["sourceUpdated"] == source_updated
        assert set(manifest["files"]) == set(FILES)
        for name, digest in manifest["files"].items():
            assert digest == hashlib.sha256((out / date_name / name).read_bytes()).hexdigest()
