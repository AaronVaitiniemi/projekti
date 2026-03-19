from datetime import datetime

from pytest import approx

from src.strategy_london_momentum_pullback_v4 import generate_trades_for_day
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
        "IMPULSE_MIN_PIPS": 5.0,
        "IMPULSE_BODY_MIN_FRAC": 0.6,
        "MAX_PULLBACK_BARS": 3,
        "PULLBACK_FRAC": 0.5,
        "ENTRY_CONFIRM_BARS": 1,
        "SL_BUFFER_PIPS": 2.0,
        "TP_R": 2.0,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 30,
    }


def test_impulse_pullback_confirm_long():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 30, 1.1000, 1.1012, 1.0998, 1.1010),
        make_bar(8, 35, 1.1010, 1.1011, 1.1004, 1.1006),
        make_bar(8, 40, 1.1006, 1.1013, 1.1005, 1.1009),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_time == datetime(2025, 11, 10, 8, 40)
    assert trade.entry_price == approx(1.1009)
    assert trade.stop_price == approx(1.0996)
    assert trade.target_price == approx(1.1035)
    assert trade.meta["as_range_pips"] == approx(20.0)
    assert trade.meta["reclaim_bars"] == 1


def test_no_pullback_no_trade():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 30, 1.1000, 1.1012, 1.0998, 1.1010),
        make_bar(8, 35, 1.1010, 1.1012, 1.1008, 1.1011),
        make_bar(8, 40, 1.1011, 1.1014, 1.1009, 1.1012),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert trades == []
