"""Priority of a shortage, decided in code (the model never ranks)."""

from __future__ import annotations

from typing import Literal

Priority = Literal["HIGH", "MEDIUM", "LOW"]

SHORTAGE = 1
TENSION = 2
DISCONTINUED = 3


def priority(status: int, is_mitm: bool, alternatives: int) -> Priority:
    """HIGH: MITM in shortage, MITM with no alternative, or a discontinued product with no
    available alternative (MITM or not). MEDIUM: MITM in tension, or non-MITM in shortage
    with at most one alternative. Any other status (discontinued with an alternative, back
    in stock) and every other case is LOW."""
    if status == DISCONTINUED and alternatives == 0:
        return "HIGH"
    if status not in (SHORTAGE, TENSION):
        return "LOW"
    if is_mitm:
        return "HIGH" if status == SHORTAGE or alternatives == 0 else "MEDIUM"
    if status == SHORTAGE and alternatives <= 1:
        return "MEDIUM"
    return "LOW"
