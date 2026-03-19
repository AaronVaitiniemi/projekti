"""Strategy A placeholder."""

from __future__ import annotations

from common.models import Quote, Signal


def generate_signal(latest: Quote) -> Signal:
    return Signal(symbol=latest.symbol, direction="flat", reason="placeholder")
