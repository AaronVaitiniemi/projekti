from datetime import datetime

from pytest import approx

from src.strategy_v8_breakout import generate_trades_for_day_v8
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


def test_v8_skips_without_atr():
    bars = [make_bar(8, 0, 1.1000, 1.1003, 1.0998, 1.1001)]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 22.0,
        "BREAKOUT_PIPS": 1.5,
        "SL_BUFFER_PIPS": 0.5,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
    }

    trades = generate_trades_for_day_v8(bars, levels, cfg, daily_state={"atr_pips": None})

    assert trades == []


def test_v8_long_breakout_builds_trade():
    bars = [make_bar(8, 0, 1.1000, 1.1003, 1.0998, 1.1001)]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 22.0,
        "K_ASIA_ATR": 0.55,
        "BREAKOUT_PIPS": 1.5,
        "SL_BUFFER_PIPS": 0.5,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
    }
    daily_state = {"atr_pips": 30.0}

    trades = generate_trades_for_day_v8(bars, levels, cfg, daily_state=daily_state)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_price == approx(1.10015)
    assert trade.stop_price == approx(1.09895)
    assert trade.target_price == approx(1.10231)
    assert trade.meta["as_range_pips"] == approx(10.0)
    assert trade.meta["minutes_from_trade_start"] == 0


def test_v8_jpy_pip_size_short_breakout():
    bars = [make_bar(8, 5, 149.90, 150.02, 149.82, 149.88)]
    levels = {"AS_high": 150.00, "AS_low": 149.85}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 22.0,
        "K_ASIA_ATR": 0.55,
        "BREAKOUT_PIPS": 1.5,
        "SL_BUFFER_PIPS": 0.5,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.01",
        "MAX_TRADES_PER_DAY": 1,
    }
    daily_state = {"atr_pips": 40.0}

    trades = generate_trades_for_day_v8(bars, levels, cfg, daily_state=daily_state)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_price == approx(149.835)
    assert trade.stop_price == approx(150.005)
    assert trade.target_price == approx(149.529)
