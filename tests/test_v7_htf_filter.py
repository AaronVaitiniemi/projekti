from datetime import datetime

from src.strategy_asian_london_v7 import generate_trades_for_day
from src.trading_types import BarRecord


def make_bar(hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    return BarRecord(
        timestamp=datetime(2025, 11, 10, hour, minute),
        open=open_,
        high=high,
        low=low,
        close=close,
        tick_volume=1.0,
        volume=1.0,
        spread=0.0001,
    )


def _base_cfg() -> dict:
    return {
        "AS_RANGE_MIN_PIPS": 5.0,
        "AS_RANGE_MAX_PIPS": 20.0,
        "SWEEP_BUFFER_PIPS": 0.0,
        "RECLAIM_MAX_BARS": 3,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
        "MIN_SL_PIPS": 2.0,
        "MAX_SL_PIPS": 20.0,
        "K_ASIA": 0.5,
        "K_ATR": 0.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "TP_MODE": "AS_LEVEL",
    }


def test_htf_bias_filters_short_allows_long():
    h1_map = {
        datetime(2025, 11, 10, 7, 0): (1.2000, 1.1000),
    }
    cfg = _base_cfg()
    cfg["HTF_FILTER"] = True
    cfg["H1_BIAS_MAP"] = h1_map

    long_bars = [
        make_bar(8, 0, 1.1002, 1.1003, 1.0995, 1.1001),
        make_bar(8, 5, 1.1001, 1.1004, 1.1000, 1.1002),
    ]
    long_trades = generate_trades_for_day(
        long_bars,
        {"AS_high": 1.1010, "AS_low": 1.1000},
        cfg,
        daily_state={},
    )
    assert len(long_trades) == 1
    assert long_trades[0].direction == "long"

    short_bars = [
        make_bar(8, 0, 1.1002, 1.1015, 1.1001, 1.1009),
        make_bar(8, 5, 1.1009, 1.1010, 1.1000, 1.1004),
    ]
    short_trades = generate_trades_for_day(
        short_bars,
        {"AS_high": 1.1010, "AS_low": 1.1000},
        cfg,
        daily_state={},
    )
    assert short_trades == []
