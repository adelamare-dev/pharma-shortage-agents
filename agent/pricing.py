"""What a model call costs, from the token counts the provider reports."""

from __future__ import annotations

# Source: docs.mistral.ai/inference/pricing, read 2026-11-24.
# USD per million tokens, as (input, output).
PRICES_USD_PER_MILLION: dict[str, tuple[float, float]] = {
    "ministral-14b-2512": (0.20, 0.20),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Cost of one call in USD, or None when the model has no known price."""
    prices = PRICES_USD_PER_MILLION.get(model)
    if prices is None:
        return None
    per_input, per_output = prices
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000
