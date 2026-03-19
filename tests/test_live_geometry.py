from __future__ import annotations

from datetime import datetime, timezone

from live.run_live import _trade_to_intent, _valid_geometry
from src.trading_types import Trade


def test_valid_geometry_buy() -> None:
    intent = {"side": "BUY", "entry_ref": 1.2000, "sl": 1.1980, "tp": 1.2050}
    assert _valid_geometry(intent) is True


def test_invalid_geometry_buy() -> None:
    intent = {"side": "BUY", "entry_ref": 1.2000, "sl": 1.2010, "tp": 1.2050}
    assert _valid_geometry(intent) is False


def test_trade_mapping_geometry_ok() -> None:
    trade = Trade(
        direction="long",
        entry_time=datetime(2026, 2, 16, tzinfo=timezone.utc),
        entry_price=1.2000,
        stop_price=1.1990,
        target_price=1.2020,
        meta={},
    )
    intent = _trade_to_intent("GBPUSD", trade, "B")
    assert intent["side"] == "BUY"
    assert _valid_geometry(intent) is True


def test_trade_mapping_geometry_invalid() -> None:
    trade = Trade(
        direction="long",
        entry_time=datetime(2026, 2, 16, tzinfo=timezone.utc),
        entry_price=1.2000,
        stop_price=1.2010,
        target_price=1.2020,
        meta={},
    )
    intent = _trade_to_intent("GBPUSD", trade, "B")
    assert _valid_geometry(intent) is False
