from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from scripts import collect_snapshot
from scripts.collect_snapshot import (
    StaleSourceError,
    collect,
    latest_manifest,
    prunable,
    same_dispo,
)

EXPECTED = {
    "CIS_bdpm.txt",
    "CIS_COMPO_bdpm.txt",
    "CIS_GENER_bdpm.txt",
    "CIS_CIP_Dispo_Spec.txt",
    "CIS_MITM.txt",
    "EXPORT_WEB_CEP.txt",
}


def test_collect_writes_files_and_manifest(tmp_path):
    urls: list[str] = []

    def fake_fetch(url: str) -> bytes:
        urls.append(url)
        return b"x"

    out = collect(tmp_path, date(2026, 11, 17), fake_fetch, source_updated=date(2026, 11, 3))
    assert out == tmp_path / "2026-11-17"
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["snapshotDate"] == "2026-11-17"
    assert manifest["sourceUpdated"] == "2026-11-03"
    assert set(manifest["files"]) == EXPECTED
    digest = hashlib.sha256(b"x").hexdigest()
    assert all(v == digest for v in manifest["files"].values())
    assert all((out / name).read_bytes() == b"x" for name in EXPECTED)
    assert len(urls) == 6
    assert any(u.endswith("/download/file/CIS_MITM.txt") for u in urls)
    assert any(u.endswith("EXPORT_WEB_CEP.txt") and "edqm" in u for u in urls)


def test_collect_source_updated_defaults_to_null(tmp_path):
    out = collect(tmp_path, date(2026, 11, 17), lambda url: b"x")
    assert json.loads((out / "manifest.json").read_text(encoding="utf-8"))["sourceUpdated"] is None


def test_collect_failure_leaves_no_dated_dir(tmp_path):
    calls = 0

    def failing_fetch(url: str) -> bytes:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise OSError("network down")
        return b"x"

    with pytest.raises(OSError):
        collect(tmp_path, date(2026, 11, 17), failing_fetch)
    assert list(tmp_path.iterdir()) == []


def _snapshot(root, name, source_updated, dispo=b"x"):
    folder = root / name
    folder.mkdir()
    manifest = {
        "snapshotDate": name,
        "sourceUpdated": source_updated,
        "files": {"CIS_CIP_Dispo_Spec.txt": hashlib.sha256(dispo).hexdigest()},
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def _no_fetch(url: str) -> bytes:
    raise AssertionError("fetch must not be called")


@pytest.mark.parametrize("given", [date(2026, 11, 3), date(2026, 11, 1)])
def test_collect_refuses_a_source_date_that_does_not_advance(tmp_path, given):
    _snapshot(tmp_path, "2026-11-04", "2026-11-03")
    before = sorted(p.name for p in tmp_path.iterdir())
    with pytest.raises(StaleSourceError, match="does not advance"):
        collect(tmp_path, date(2026, 11, 17), _no_fetch, source_updated=given)
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_collect_refuses_without_source_updated_when_a_snapshot_exists(tmp_path):
    _snapshot(tmp_path, "2026-11-04", "2026-11-03")
    with pytest.raises(StaleSourceError, match="--source-updated is required"):
        collect(tmp_path, date(2026, 11, 17), _no_fetch)
    assert [p.name for p in tmp_path.iterdir()] == ["2026-11-04"]


def test_collect_accepts_any_date_when_the_latest_manifest_has_none(tmp_path):
    _snapshot(tmp_path, "2026-11-04", None)
    out = collect(tmp_path, date(2026, 11, 17), lambda url: b"x", source_updated=date(2026, 1, 1))
    assert out.name == "2026-11-17"
    out2 = collect(tmp_path, date(2026, 11, 18), lambda url: b"x", source_updated=date(2026, 11, 5))
    assert out2.exists()


def test_latest_manifest_ignores_undated_folders(tmp_path):
    assert latest_manifest(tmp_path) is None
    _snapshot(tmp_path, "2026-11-04", "2026-11-03")
    (tmp_path / ".2026-12-01.partial").mkdir()
    latest = latest_manifest(tmp_path)
    assert latest is not None
    assert latest["snapshotDate"] == "2026-11-04"


def test_same_dispo_compares_the_availability_hash():
    a = {"files": {"CIS_CIP_Dispo_Spec.txt": "aa"}}
    assert same_dispo(a, {"files": {"CIS_CIP_Dispo_Spec.txt": "aa"}})
    assert not same_dispo(a, {"files": {"CIS_CIP_Dispo_Spec.txt": "bb"}})


def test_prunable_lists_all_but_the_two_newest(tmp_path):
    for name in ("2026-11-03", "2026-10-01", "2026-12-01"):
        _snapshot(tmp_path, name, None)
    (tmp_path / "notes").mkdir()
    assert [p.name for p in prunable(tmp_path)] == ["2026-10-01"]


def test_prunable_is_empty_with_two_snapshots(tmp_path):
    for name in ("2026-11-03", "2026-10-01"):
        _snapshot(tmp_path, name, None)
    assert prunable(tmp_path) == []


def _run_main(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["collect_snapshot.py", *args])
    monkeypatch.setattr(collect_snapshot, "_http_fetch", lambda url: b"y")
    collect_snapshot.main()


def test_main_without_prune_deletes_nothing_and_prints_the_command(tmp_path, monkeypatch, capsys):
    _snapshot(tmp_path, "2026-09-01", "2026-09-01")
    _snapshot(tmp_path, "2026-10-01", "2026-10-01")
    _run_main(monkeypatch, "--out", str(tmp_path), "--source-updated", "2026-11-01")
    out = capsys.readouterr().out
    assert (tmp_path / "2026-09-01").exists()
    assert "2026-09-01" in out
    assert f'collect_snapshot.py --out "{tmp_path}" --prune' in out


def test_main_with_prune_removes_the_oldest(tmp_path, monkeypatch):
    for name in ("2026-09-01", "2026-10-01", "2026-11-01"):
        _snapshot(tmp_path, name, name)
    _run_main(monkeypatch, "--out", str(tmp_path), "--prune")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-10-01", "2026-11-01"]


def test_main_with_prune_says_when_nothing_is_removed(tmp_path, monkeypatch, capsys):
    for name in ("2026-10-01", "2026-11-01"):
        _snapshot(tmp_path, name, name)
    _run_main(monkeypatch, "--out", str(tmp_path), "--prune")
    assert "Nothing to prune" in capsys.readouterr().out
    assert len(list(tmp_path.iterdir())) == 2


def test_main_warns_when_availability_is_unchanged(tmp_path, monkeypatch, capsys):
    _snapshot(tmp_path, "2026-10-01", "2026-10-01", dispo=b"y")
    _run_main(monkeypatch, "--out", str(tmp_path), "--source-updated", "2026-11-01")
    assert "availability file is identical" in capsys.readouterr().out
    assert (tmp_path / date.today().isoformat()).is_dir()


def test_main_exits_2_on_a_stale_source(tmp_path, monkeypatch, capsys):
    _snapshot(tmp_path, "2026-10-01", "2026-10-01")
    with pytest.raises(SystemExit) as exc:
        _run_main(monkeypatch, "--out", str(tmp_path), "--source-updated", "2026-10-01")
    assert exc.value.code == 2
    assert "does not advance" in capsys.readouterr().err


def test_only_exact_iso_folder_names_are_snapshots(tmp_path):
    for name in ("2026-10-01", "2026-11-01", "2026-12-01", "20261104", "2026-W45-3"):
        _snapshot(tmp_path, name, None)
    latest = latest_manifest(tmp_path)
    assert latest is not None
    assert latest["snapshotDate"] == "2026-12-01"
    assert [p.name for p in prunable(tmp_path)] == ["2026-10-01"]
