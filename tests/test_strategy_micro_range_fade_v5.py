from datetime import datetime

from pytest import approx

from src.strategy_micro_range_fade_v5 import generate_trades_for_day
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
        "MICRO_LOOKBACK_BARS": 3,
        "MICRO_RANGE_MIN_PIPS": 2.0,
        "MICRO_RANGE_MAX_PIPS": 10.0,
        "SWEEP_PIPS": 1.0,
        "MICRO_RECLAIM_BARS": 2,
        "SL_BUFFER_PIPS": 2.0,
        "TP_R": 2.0,
        "COOLDOWN_BARS": 0,
        "MAX_TRADES_PER_DAY": 2,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
    }


def test_micro_range_short_reclaim_trade():
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.1000, 1.1002),
        make_bar(8, 5, 1.1002, 1.1003, 1.1001, 1.1002),
        make_bar(8, 10, 1.1001, 1.1004, 1.1000, 1.1001),
        make_bar(8, 15, 1.1003, 1.1006, 1.1002, 1.1003),
    ]

    trades = generate_trades_for_day(bars, {}, default_cfg())

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_time == datetime(2025, 11, 10, 8, 15)
    assert trade.entry_price == approx(1.1003)
    assert trade.stop_price == approx(1.1008)
    assert trade.target_price == approx(1.0993)
    assert trade.meta["reclaim_bars"] == 1
    assert trade.meta["sweep_size_pips"] == approx(2.0)


def test_micro_range_no_reclaim_no_trade():
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.1000, 1.1002),
        make_bar(8, 5, 1.1002, 1.1003, 1.1001, 1.1002),
        make_bar(8, 10, 1.1001, 1.1004, 1.1000, 1.1001),
        make_bar(8, 15, 1.1004, 1.1006, 1.1003, 1.1005),
        make_bar(8, 20, 1.1005, 1.1007, 1.1004, 1.1006),
    ]

    trades = generate_trades_for_day(bars, {}, default_cfg())

    assert trades == []


def test_micro_range_cooldown_blocks_second_trade():
    cfg = default_cfg() | {"MICRO_LOOKBACK_BARS": 2, "COOLDOWN_BARS": 2}
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.1000, 1.1002),
        make_bar(8, 5, 1.1002, 1.1003, 1.1001, 1.1002),
        make_bar(8, 10, 1.1003, 1.1006, 1.1002, 1.1003),
        make_bar(8, 15, 1.1002, 1.1004, 1.1001, 1.1002),
        make_bar(8, 20, 1.1003, 1.1006, 1.1002, 1.1003),
    ]

    trades = generate_trades_for_day(bars, {}, cfg)

    assert len(trades) == 1
