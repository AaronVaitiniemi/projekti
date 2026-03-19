from datetime import datetime

from pytest import approx

from src.strategy_asian_london_v3_breakout import generate_trades_for_day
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
        "AS_RANGE_MIN_PIPS": 20,
        "AS_RANGE_MAX_PIPS": 30,
        "BREAKOUT_PIPS": 2.0,
        "HOLD_BARS": 2,
        "SL_BUFFER_PIPS": 2.0,
        "TP_R": 2.0,
    }


def test_breakout_hold_generates_trade():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 30, 1.1021, 1.1024, 1.1019, 1.10225),
        make_bar(8, 35, 1.1022, 1.1025, 1.1021, 1.10230),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_time == datetime(2025, 11, 10, 8, 35)
    assert trade.entry_price == approx(1.10230)
    assert trade.stop_price == approx(1.10180)
    assert trade.target_price == approx(1.10330)
    assert trade.meta["as_range_pips"] == approx(20.0)
    assert trade.meta["reclaim_bars"] == 2


def test_breakout_fails_without_hold():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 30, 1.1021, 1.1024, 1.1018, 1.1020),
        make_bar(8, 35, 1.1020, 1.1021, 1.1019, 1.10205),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert trades == []
