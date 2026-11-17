from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from scripts.collect_snapshot import collect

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
