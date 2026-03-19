from datetime import datetime

from src.execution import simulate_trade
from src.strategy_asian_london_v7 import generate_trades_for_day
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


def _cfg(tp_r: float) -> dict:
    return {
        "AS_RANGE_MIN_PIPS": 5.0,
        "AS_RANGE_MAX_PIPS": 20.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
        "MIN_SL_PIPS": 1.0,
        "MAX_SL_PIPS": 50.0,
        "K_ASIA": 0.5,
        "K_ATR": 0.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "TP_MODE": "R",
        "TP_R": tp_r,
    }


def test_v7_tp_r_changes_result_r():
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.0996, 1.1001),
        make_bar(8, 5, 1.1002, 1.1003, 1.1000, 1.1001),
        make_bar(8, 10, 1.1001, 1.1008, 1.1000, 1.1005),
        make_bar(8, 15, 1.1004, 1.1004, 1.0996, 1.0998),
    ]
    levels = {"AS_high": 1.1010, "AS_low": 1.1000}

    cfg_fast = _cfg(1.0)
    trade_fast = generate_trades_for_day(bars, levels, cfg_fast)[0]
    exit_time, exit_price, _ = simulate_trade(
        trade_fast, [b for b in bars if b.timestamp >= trade_fast.entry_time], cfg_fast
    )
    risk_fast = abs(trade_fast.entry_price - trade_fast.stop_price)
    result_fast = (exit_price - trade_fast.entry_price) / risk_fast

    cfg_slow = _cfg(2.0)
    trade_slow = generate_trades_for_day(bars, levels, cfg_slow)[0]
    exit_time, exit_price, _ = simulate_trade(
        trade_slow, [b for b in bars if b.timestamp >= trade_slow.entry_time], cfg_slow
    )
    risk_slow = abs(trade_slow.entry_price - trade_slow.stop_price)
    result_slow = (exit_price - trade_slow.entry_price) / risk_slow

    assert result_fast > 0
    assert result_slow < 0
