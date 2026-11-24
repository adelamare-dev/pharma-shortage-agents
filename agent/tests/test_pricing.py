from __future__ import annotations

import pytest

from pricing import cost_usd


def test_cost_of_the_current_model():
    assert cost_usd("ministral-14b-2512", 1_000_000, 500_000) == pytest.approx(0.30)


def test_unknown_model_has_no_cost():
    assert cost_usd("unknown-model", 10, 10) is None
