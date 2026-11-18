from __future__ import annotations

import pytest

from priority import priority


@pytest.mark.parametrize(
    ("status", "is_mitm", "alternatives", "expected"),
    [
        (1, True, 3, "HIGH"),
        (2, True, 0, "HIGH"),
        (2, True, 2, "MEDIUM"),
        (1, False, 0, "MEDIUM"),
        (1, False, 1, "MEDIUM"),
        (1, False, 2, "LOW"),
        (2, False, 0, "LOW"),
        (3, True, 0, "HIGH"),
        (3, False, 0, "HIGH"),
        (3, True, 1, "LOW"),
        (3, False, 1, "LOW"),
        (4, True, 0, "LOW"),
        (2, True, 1, "MEDIUM"),
    ],
)
def test_priority(status, is_mitm, alternatives, expected):
    assert priority(status, is_mitm, alternatives) == expected
