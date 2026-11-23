from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import shortage_store
from shortage_api import router
from shortage_store import ShortageStore

# CIS 100 (MITM, in shortage) has one same-substance alternative (200).
# CIS 300 is a non-MITM tension without alternative.
# CIS 400 changed long before the window.
# CIS 500 changed status between the two snapshots without a new `updated`.
# CIS 600 only exists in the older snapshot.
SPECIALTIES = {
    "100": ("ALPHA 500 mg", "HOLDER ONE"),
    "200": ("ALPHA GENERIC 500 mg", "HOLDER TWO"),
    "300": ("BETA 10 mg", "HOLDER THREE"),
    "400": ("GAMMA 5 mg", "HOLDER FOUR"),
    "500": ("DELTA 1 mg", "HOLDER FIVE"),
    "600": ("EPSILON 2 mg", "HOLDER SIX"),
}
MITM_CIS = "100"
SUBSTANCES = {"100": "s1", "200": "s1", "300": "s2", "400": "s3", "500": "s4", "600": "s5"}

OLD_DISPO = [
    ("500", "", 2, "01/01/2026", "01/01/2026"),
    ("600", "", 1, "01/10/2026", "01/10/2026"),
]
NEW_DISPO = [
    ("100", "", 1, "10/11/2026", "12/11/2026"),
    ("300", "3400930000300", 2, "05/11/2026", "06/11/2026"),
    ("400", "", 4, "01/01/2026", "01/01/2026"),
    ("500", "", 1, "01/01/2026", "01/01/2026"),
]


def write_snapshot(root: Path, name: str, source_updated: str | None, dispo: list[tuple]) -> None:
    folder = root / name
    folder.mkdir(parents=True)
    crlf = "\r\n"
    files = {
        "CIS_CIP_Dispo_Spec.txt": [
            "\t".join([cis, cip, str(status), f"status {status}", start, updated, "", f"https://ansm.example/{cis}"])
            for cis, cip, status, start, updated in dispo
        ],
        "CIS_COMPO_bdpm.txt": [
            "\t".join([cis, "comprimé", code, code.upper(), "500 mg", "un comprimé", "SA", "1"])
            for cis, code in SUBSTANCES.items()
        ],
        "CIS_GENER_bdpm.txt": [],
        "CIS_bdpm.txt": [
            "\t".join([cis, name, "comprimé", "orale", "Autorisée", "", "", "", "", "", holder, ""])
            for cis, (name, holder) in SPECIALTIES.items()
        ],
        "CIS_MITM.txt": ["\t".join([MITM_CIS, "ALPHA", "ATC", "https://example"])],
    }
    for filename, lines in files.items():
        (folder / filename).write_bytes("".join(line + crlf for line in lines).encode("cp1252"))
    manifest = {"snapshotDate": name, "sourceUpdated": source_updated, "files": {}}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    write_snapshot(tmp_path, "2026-11-03", "2026-10-30", OLD_DISPO)
    write_snapshot(tmp_path, "2026-11-17", "2026-11-03", NEW_DISPO)
    return tmp_path


def write_cases(path: Path, cis_by_scenario: dict[str, str]) -> Path:
    cases = [{"scenario": s, "cis": c, "synthetic": False, "why": "test"} for s, c in cis_by_scenario.items()]
    path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return path


def case_file(tmp_path: Path, monkeypatch, first: str) -> None:
    # `first` is the CIS of one scenario; the three others point at unknown CIS.
    scenarios = ("same_substance", "ght_transfer", "other_strength_or_form", "no_alternative")
    mapping: dict[str, str] = dict(zip(scenarios, [first, "9001", "9002", "9003"]))
    monkeypatch.setenv("CASES_FILE", str(write_cases(tmp_path / "cases.json", mapping)))


@pytest.fixture
def client_for(monkeypatch):
    def build(snapshot_root: Path) -> TestClient:
        monkeypatch.setattr(shortage_store, "_store", ShortageStore(snapshot_root))
        app = FastAPI()
        app.include_router(router)
        return TestClient(app)

    return build


@pytest.fixture
def client(root, client_for) -> TestClient:
    return client_for(root)


def by_cis(body: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for signal in body["signals"]:
        out.setdefault(signal["cis"], []).append(signal)
    return out


def test_signals_default_since_is_14_days_before_source_update(client):
    # BDPM is published monthly, so the window is measured from the source date.
    body = client.get("/api/shortages/signals").json()
    assert body["snapshotDate"] == "2026-11-17"
    assert body["sourceUpdated"] == "2026-11-03"
    assert body["since"] == "2026-10-20"
    assert {s["cis"] for s in body["signals"]} == {"100", "300", "500", "600"}


def test_signals_default_since_falls_back_to_snapshot_date(tmp_path, client_for):
    write_snapshot(tmp_path, "2026-11-17", None, NEW_DISPO)
    body = client_for(tmp_path).get("/api/shortages/signals").json()
    assert body["sourceUpdated"] is None
    assert body["since"] == "2026-11-03"


def test_signals_include_priority_and_mitm(client):
    signals = by_cis(client.get("/api/shortages/signals").json())
    high = signals["100"][0]
    assert high == {
        "cis": "100",
        "cip13": None,
        "name": "ALPHA 500 mg",
        "holder": "HOLDER ONE",
        "kind": "new_shortage",
        "status": 1,
        "label": "status 1",
        "updated": "2026-11-12",
        "ansmUrl": "https://ansm.example/100",
        "isMitm": True,
        "alternatives": 1,
        "priority": "HIGH",
        "synthetic": False,
        "demoCase": False,
        "substance": {"key": "s1", "label": "S1"},
    }
    tension = signals["300"][0]
    assert (tension["isMitm"], tension["alternatives"], tension["priority"]) == (False, 0, "LOW")
    assert tension["cip13"] == "3400930000300"


def test_signals_carry_substance_key_and_label(tmp_path, client_for):
    dispo = [("100", "3400930000100", 1, "10/11/2026", "12/11/2026"), ("100", "3400930000101", 2, "10/11/2026", "12/11/2026")]
    write_snapshot(tmp_path, "2026-11-17", "2026-11-03", dispo)
    signals = client_for(tmp_path).get("/api/shortages/signals").json()["signals"]
    assert len(signals) == 2
    assert all(s["substance"]["key"] and s["substance"]["label"] for s in signals)
    assert {s["substance"]["key"] for s in signals} == {"s1"}


def test_signals_merge_diff_kinds(client):
    signals = by_cis(client.get("/api/shortages/signals").json())
    assert [s["kind"] for s in signals["500"]] == ["status_change"]
    assert signals["500"][0]["priority"] == "MEDIUM"
    removed = signals["600"][0]
    assert removed["kind"] == "removed"
    assert (removed["priority"], removed["alternatives"]) == ("LOW", 0)


def test_signals_since_entry_wins_over_diff_for_same_presentation(tmp_path, client_for):
    # Status 2 -> 1 with `updated` inside the window: both rules fire for CIS 100.
    write_snapshot(tmp_path, "2026-11-03", "2026-10-30", [("100", "", 2, "01/10/2026", "01/10/2026")])
    write_snapshot(tmp_path, "2026-11-17", "2026-11-03", [("100", "", 1, "10/11/2026", "12/11/2026")])
    signals = client_for(tmp_path).get("/api/shortages/signals").json()["signals"]
    assert [(s["cis"], s["kind"]) for s in signals] == [("100", "new_shortage")]


def test_signals_are_ordered_by_priority_then_date(client):
    signals = client.get("/api/shortages/signals").json()["signals"]
    # HIGH (100), MEDIUM (500), then the two LOW ones newest first (300 on 06/11, 600 on the older snapshot's date).
    assert [(s["cis"], s["priority"]) for s in signals] == [
        ("100", "HIGH"),
        ("500", "MEDIUM"),
        ("300", "LOW"),
        ("600", "LOW"),
    ]
    low = [s["updated"] for s in signals if s["priority"] == "LOW"]
    assert low == sorted(low, reverse=True)


def test_unknown_specialty_serializes_null_name_and_holder(tmp_path, client_for):
    write_snapshot(tmp_path, "2026-11-17", "2026-11-03", [("999", "", 1, "10/11/2026", "12/11/2026")])
    signal = client_for(tmp_path).get("/api/shortages/signals").json()["signals"][0]
    assert (signal["cis"], signal["name"], signal["holder"]) == ("999", None, None)


def test_future_since_returns_empty_list(client):
    response = client.get("/api/shortages/signals", params={"since": "2030-01-01"})
    assert response.status_code == 200
    assert response.json()["since"] == "2030-01-01"
    assert response.json()["signals"] == []


def test_invalid_since_is_422(client):
    assert client.get("/api/shortages/signals", params={"since": "not-a-date"}).status_code == 422


def test_empty_snapshot_root_is_503(tmp_path, client_for):
    client = client_for(tmp_path / "missing")
    response = client.get("/api/shortages/signals")
    assert response.status_code == 503
    assert "snapshot" in response.json()["detail"].lower()
    assert client.post("/api/shortages/reset").json() == {"status": "reset"}


def test_reset_reloads_snapshots(root, client):
    assert client.get("/api/shortages/signals").status_code == 200
    write_snapshot(root, "2026-11-20", "2026-11-10", NEW_DISPO)
    assert client.get("/api/shortages/signals").json()["snapshotDate"] == "2026-11-17"
    client.post("/api/shortages/reset")
    assert client.get("/api/shortages/signals").json()["snapshotDate"] == "2026-11-20"


def test_store_signals_take_a_date(root):
    store = ShortageStore(root)
    assert store.snapshot.date == date(2026, 11, 17)
    assert store.signals(date(2030, 1, 1)) == []


def test_demo_case_outside_window_is_pinned_first(root, client_for, monkeypatch):
    # CIS 400's only line (01/01/2026) is older than `since`; it is still listed, before the HIGH signal.
    case_file(root, monkeypatch, "400")
    signals = client_for(root).get("/api/shortages/signals").json()["signals"]
    assert signals[0]["cis"] == "400"
    assert signals[0]["demoCase"] is True
    assert [s["cis"] for s in signals[1:]] == ["100", "500", "300", "600"]
    assert all(s["demoCase"] is False for s in signals[1:])


def test_demo_case_inside_window_is_flagged_once(root, client_for, monkeypatch):
    case_file(root, monkeypatch, "100")
    signals = client_for(root).get("/api/shortages/signals").json()["signals"]
    assert [s["cis"] for s in signals].count("100") == 1
    assert signals[0]["cis"] == "100" and signals[0]["demoCase"] is True


def test_demo_case_is_listed_for_a_future_since(root, client_for, monkeypatch):
    case_file(root, monkeypatch, "400")
    body = client_for(root).get("/api/shortages/signals", params={"since": "2030-01-01"}).json()
    assert [(s["cis"], s["demoCase"]) for s in body["signals"]] == [("400", True)]


def test_missing_cases_file_pins_nothing(root, client_for, monkeypatch):
    monkeypatch.setenv("CASES_FILE", str(root / "absent.json"))
    signals = client_for(root).get("/api/shortages/signals").json()["signals"]
    assert {s["cis"] for s in signals} == {"100", "300", "500", "600"}
    assert all(s["demoCase"] is False for s in signals)


def test_stored_notes_are_capped(root):
    store = ShortageStore(root)
    for i in range(shortage_store.MAX_STORED_NOTES + 1):
        store.apply_effects(f"key-{i}", "100", ["prescriber_note"], {"note": f"note {i}"})
    notes = store.notes()
    assert len(notes) == shortage_store.MAX_STORED_NOTES == 100
    assert notes[0]["note"] == "note 1"
    assert notes[-1]["note"] == "note 100"


def test_previous_status_is_served_only_when_known(client):
    rows = {(s["cis"], s["cip13"]): s for s in client.get("/api/shortages/signals").json()["signals"]}
    # CIS 500 went from tension (2) to shortage (1); CIS 100 and 300 are new, CIS 600 was removed.
    assert rows[("500", None)]["previousStatus"] == 2
    assert "previousStatus" not in rows[("100", None)]
    assert "previousStatus" not in rows[("300", "3400930000300")]
    assert "previousStatus" not in rows[("600", None)]


def test_one_snapshot_serves_no_previous_status(tmp_path, client_for):
    write_snapshot(tmp_path, "2026-11-17", "2026-11-03", NEW_DISPO)
    body = client_for(tmp_path).get("/api/shortages/signals").json()
    assert body["signals"]
    assert all("previousStatus" not in s for s in body["signals"])
