from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Agent modules import flat (`from tools import ...`), so `agent/` must be on
# the path whatever directory pytest starts from.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Clients need a key to be constructed; no offline test sends a request.
os.environ.setdefault("MISTRAL_API_KEY", "offline-test-key")


@pytest.fixture
def store(tmp_path: Path, monkeypatch):
    """A store over two small snapshots: CIS 100 is in shortage, 200 is its same-substance alternative."""
    import shortage_store
    from tests.test_shortage_api import NEW_DISPO, OLD_DISPO, write_snapshot

    write_snapshot(tmp_path, "2026-11-03", "2026-10-30", OLD_DISPO)
    write_snapshot(tmp_path, "2026-11-17", "2026-11-03", NEW_DISPO)
    store = shortage_store.ShortageStore(tmp_path)
    monkeypatch.setattr(shortage_store, "_store", store)
    return store
