"""In-memory shortage store: the single source of every figure the app shows.

Tools and REST routes only call this module. It holds no data yet; the
`snapshot` it returns backs the figures of the figure guard, and `reset`
restores the initial state.
"""

from __future__ import annotations

import threading


class ShortageStore:
    """Process-wide state of the demo. A lock guards every read and `reset`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Restore the initial state."""
        with self._lock:
            pass

    def snapshot(self) -> dict:
        """Every figure the store holds, as one document."""
        with self._lock:
            return {}


# One store per process, not per request: tools run outside requests and in threads.
_store = ShortageStore()


def get_store() -> ShortageStore:
    """The process-wide store."""
    return _store
