"""REST access to the shortage store, for the web UI and the e2e harness."""

from __future__ import annotations

from fastapi import APIRouter

from shortage_store import get_store

router = APIRouter(prefix="/api/shortages")


@router.post("/reset")
def reset() -> dict:
    """Restore the initial data."""
    get_store().reset()
    return {"status": "reset"}
