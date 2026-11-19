"""REST access to the shortage store, for the web UI and the e2e harness."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException

from shortage_store import NoSnapshotError, get_store

router = APIRouter(prefix="/api/shortages")

DEFAULT_WINDOW = timedelta(days=14)


@router.get("/signals")
def signals(since: date | None = None) -> dict:
    """Prioritised signals since `since` (default: 14 days before the source update).

    The window starts at the source's publication date, not the collection date:
    BDPM is published monthly, so a window counted from the collection date would
    miss almost every recent change.
    """
    store = get_store()
    try:
        snapshot = store.snapshot
    except NoSnapshotError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    start = since or (snapshot.source_updated or snapshot.date) - DEFAULT_WINDOW
    return {
        "snapshotDate": snapshot.date.isoformat(),
        "sourceUpdated": snapshot.source_updated.isoformat() if snapshot.source_updated else None,
        "since": start.isoformat(),
        "signals": store.signals(start),
    }


@router.post("/reset")
def reset() -> dict:
    """Drop the loaded snapshots so the next request reloads them."""
    get_store().reset()
    return {"status": "reset"}


@router.get("/notes")
def notes() -> dict:
    """The prescriber notes that approved plans stored (read-only)."""
    return {"notes": get_store().notes()}
