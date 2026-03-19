from datetime import datetime

from pytest import approx

from src.strategy_london_ny_v6 import generate_trades_for_day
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


def test_ny_sweep_reclaim_short_trade():
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.1000, 1.1002),
        make_bar(8, 5, 1.1002, 1.1005, 1.1001, 1.1003),
        make_bar(8, 10, 1.1003, 1.1006, 1.1002, 1.1004),
        make_bar(8, 15, 1.1004, 1.1008, 1.1003, 1.1005),
        make_bar(8, 20, 1.1005, 1.1010, 1.1004, 1.1006),
        make_bar(8, 25, 1.1006, 1.1010, 1.1005, 1.1007),
        make_bar(8, 30, 1.1007, 1.1009, 1.1002, 1.1006),
        make_bar(8, 35, 1.1006, 1.1008, 1.1001, 1.1003),
        make_bar(8, 40, 1.1003, 1.1006, 1.1000, 1.1002),
        make_bar(8, 45, 1.1002, 1.1004, 1.1001, 1.1003),
        make_bar(8, 50, 1.1003, 1.1005, 1.1002, 1.1004),
        make_bar(8, 55, 1.1004, 1.1007, 1.1003, 1.1006),
        make_bar(10, 55, 1.1006, 1.1008, 1.1004, 1.1005),
        make_bar(13, 0, 1.1006, 1.1013, 1.1005, 1.1007),
        make_bar(13, 5, 1.1007, 1.1009, 1.1004, 1.1004),
        make_bar(13, 10, 1.1003, 1.1005, 1.1000, 1.1002),
    ]

    cfg = {
        "AS_RANGE_MIN_PIPS": 4.0,
        "AS_RANGE_MAX_PIPS": 15.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MIN_BARS": 2,
        "RECLAIM_MAX_BARS": 3,
        "STOP_BUFFER_PIPS": 2.0,
        "PIP_SIZE": "0.0001",
    }

    trades = generate_trades_for_day(bars, {}, cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_time == datetime(2025, 11, 10, 13, 10)
    assert trade.entry_price == approx(1.1003)
    assert trade.target_price == approx(1.1000)
