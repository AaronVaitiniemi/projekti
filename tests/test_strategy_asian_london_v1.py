from datetime import datetime

from pytest import approx

from src.strategy_asian_london_v1 import generate_trades_for_day
from src.trading_types import BarRecord


def make_bar(hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    timestamp = datetime(2025, 11, 10, hour, minute)
    return BarRecord(
        timestamp=timestamp,
        open=open_,
        high=high,
        low=low,
        close=close,
        tick_volume=1.0,
        volume=1.0,
        spread=0.0001,
    )


def default_cfg() -> dict:
    return {
        "SWEEP_BUFFER_PIPS": 2,
        "RECLAIM_MAX_BARS": 3,
        "AS_RANGE_MIN_PIPS": 20,
        "AS_RANGE_MAX_PIPS": 30,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 30,
    }


def test_generate_trades_respects_pip_size():
    levels = {"AS_low": 1.00, "AS_high": 1.20}
    bars = [
        make_bar(8, 25, 1.01, 1.02, 0.97, 1.01),
        make_bar(8, 30, 1.02, 1.03, 1.01, 1.02),
    ]

    cfg = default_cfg() | {"PIP_SIZE": "0.01"}
    trades = generate_trades_for_day(bars, levels, cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.meta["as_range_pips"] == approx(20.0)
    assert trade.meta["sweep_size_pips"] == approx(3.0)
