from datetime import datetime

from src.execution import simulate_trade
from src.trading_types import BarRecord, Trade


def make_bar(hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    return BarRecord(
        timestamp=datetime(2025, 11, 10, hour, minute),
        open=open_,
        high=high,
        low=low,
        close=close,
        tick_volume=1.0,
        volume=1.0,
        spread=0.0002,
    )


def test_simulate_trade_sl_only():
    trade = Trade(
        direction="long",
        entry_time=datetime(2025, 11, 10, 7, 0),
        entry_price=1.1000,
        stop_price=1.0990,
        target_price=1.1020,
        meta={},
    )
    candles = [
        make_bar(7, 5, 1.1000, 1.1006, 1.0988, 1.0995),
    ]

    exit_time, exit_price, exit_reason = simulate_trade(trade, candles, {})

    assert exit_reason == "sl"
    assert exit_time == datetime(2025, 11, 10, 7, 5)
    assert exit_price == 1.0990


def test_simulate_trade_tp_only():
    trade = Trade(
        direction="long",
        entry_time=datetime(2025, 11, 10, 7, 0),
        entry_price=1.1000,
        stop_price=1.0990,
        target_price=1.1018,
        meta={},
    )
    candles = [
        make_bar(7, 5, 1.1002, 1.1022, 1.1001, 1.1020),
    ]

    exit_time, exit_price, exit_reason = simulate_trade(trade, candles, {})

    assert exit_reason == "tp"
    assert exit_time == datetime(2025, 11, 10, 7, 5)
    assert exit_price == 1.1018


def test_simulate_trade_ambiguous_sl_first():
    trade = Trade(
        direction="long",
        entry_time=datetime(2025, 11, 10, 7, 0),
        entry_price=1.1000,
        stop_price=1.0992,
        target_price=1.1008,
        meta={},
    )
    candles = [
        make_bar(7, 5, 1.1000, 1.1010, 1.0990, 1.1002),
    ]

    exit_time, exit_price, exit_reason = simulate_trade(trade, candles, {})

    assert exit_reason == "ambiguous"
    assert exit_time == datetime(2025, 11, 10, 7, 5)
    assert exit_price == 1.0992


def test_simulate_trade_short_ambiguous():
    trade = Trade(
        direction="short",
        entry_time=datetime(2025, 11, 10, 7, 0),
        entry_price=1.1000,
        stop_price=1.1015,
        target_price=1.0995,
        meta={},
    )
    candles = [
        make_bar(7, 5, 1.1013, 1.1016, 1.0994, 1.1010),
    ]

    exit_time, exit_price, exit_reason = simulate_trade(trade, candles, {})

    assert exit_reason == "ambiguous"
    assert exit_time == datetime(2025, 11, 10, 7, 5)
    assert exit_price == 1.1015


def test_simulate_trade_time_exit():
    trade = Trade(
        direction="short",
        entry_time=datetime(2025, 11, 10, 7, 0),
        entry_price=1.1000,
        stop_price=1.1015,
        target_price=1.0985,
        meta={},
    )
    candles = [
        make_bar(7, 5, 1.1001, 1.1006, 1.0999, 1.1000),
        make_bar(7, 10, 1.1000, 1.1007, 1.0998, 1.1002),
    ]

    exit_time, exit_price, exit_reason = simulate_trade(trade, candles, {})

    assert exit_reason == "time_exit"
    assert exit_time == datetime(2025, 11, 10, 7, 10)
    assert exit_price == 1.1003


def test_simulate_trade_time_exit_with_spread_add_pips():
    trade = Trade(
        direction="short",
        entry_time=datetime(2025, 11, 10, 7, 0),
        entry_price=1.1000,
        stop_price=1.1015,
        target_price=1.0985,
        meta={},
    )
    candles = [
        make_bar(7, 10, 1.1000, 1.1007, 1.0998, 1.1002),
    ]

    exit_time, exit_price, exit_reason = simulate_trade(trade, candles, {"spread_add_pips": 1.0})

    assert exit_reason == "time_exit"
    assert exit_time == datetime(2025, 11, 10, 7, 10)
    assert exit_price == 1.10035
