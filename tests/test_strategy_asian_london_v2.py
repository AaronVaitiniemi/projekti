from datetime import datetime

from pytest import approx

from src.strategy_asian_london_v2 import generate_trades_for_day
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


def test_generate_trades_long_entry():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.0997, 1.1001),
        make_bar(8, 5, 1.1003, 1.1006, 1.1001, 1.1005),
        make_bar(8, 25, 1.1001, 1.1004, 1.0997, 1.1002),
        make_bar(8, 30, 1.1003, 1.1006, 1.1001, 1.1005),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_time == datetime(2025, 11, 10, 8, 30)
    assert trade.entry_price == 1.1003
    assert trade.target_price == approx(levels["AS_high"])
    assert trade.meta["as_range_pips"] == approx(20.0)
    assert trade.meta["sweep_size_pips"] == approx(3.0)
    assert trade.meta["reclaim_bars"] == 1
    assert trade.meta["minutes_from_trade_start"] == 30


def test_generate_trades_no_reclaim():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1001, 1.1002, 1.0997, 1.0998),
        make_bar(8, 5, 1.0998, 1.1000, 1.0996, 1.0997),
        make_bar(8, 10, 1.0997, 1.1001, 1.0996, 1.0999),
        make_bar(8, 15, 1.0999, 1.1004, 1.0997, 1.1001),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert trades == []


def test_generate_trades_short_entry():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1021, 1.1025, 1.1018, 1.1022),
        make_bar(8, 5, 1.1020, 1.1027, 1.1017, 1.1018),
        make_bar(8, 25, 1.1021, 1.1027, 1.1018, 1.1019),
        make_bar(8, 30, 1.1017, 1.1019, 1.1012, 1.1013),
    ]

    trades = generate_trades_for_day(bars, levels, default_cfg())

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_time == datetime(2025, 11, 10, 8, 30)
    assert trade.entry_price == 1.1017
    assert trade.target_price == approx(levels["AS_low"])
    assert trade.meta["as_range_pips"] == approx(20.0)
    assert trade.meta["sweep_size_pips"] == approx(7.0)
    assert trade.meta["reclaim_bars"] == 1
    assert trade.meta["minutes_from_trade_start"] == 30


def test_reclaim_exact_filters_out_non_matching_trades():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.0997, 1.1001),
        make_bar(8, 5, 1.1003, 1.1006, 1.1001, 1.1005),
        make_bar(8, 25, 1.1001, 1.1004, 1.0997, 1.1002),
        make_bar(8, 30, 1.1003, 1.1006, 1.1001, 1.1005),
    ]

    cfg = default_cfg() | {"RECLAIM_EXACT_BARS": 2}
    trades = generate_trades_for_day(bars, levels, cfg)

    assert trades == []


def test_reclaim_min_filters_out_smaller_reclaims():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1021, 1.1025, 1.1018, 1.1022),
        make_bar(8, 5, 1.1020, 1.1027, 1.1017, 1.1018),
        make_bar(8, 25, 1.1021, 1.1027, 1.1018, 1.1019),
        make_bar(8, 30, 1.1017, 1.1019, 1.1012, 1.1013),
    ]

    cfg = default_cfg() | {"RECLAIM_MIN_BARS": 2}
    trades = generate_trades_for_day(bars, levels, cfg)

    assert trades == []


def test_sweep_min_filters_out_smaller_sweeps():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1002, 1.1004, 1.0997, 1.1001),
        make_bar(8, 5, 1.1003, 1.1006, 1.1001, 1.1005),
        make_bar(8, 25, 1.1001, 1.1004, 1.0997, 1.1002),
        make_bar(8, 30, 1.1003, 1.1006, 1.1001, 1.1005),
    ]

    cfg = default_cfg() | {"SWEEP_MIN_PIPS": 4.0}
    trades = generate_trades_for_day(bars, levels, cfg)

    assert trades == []


def test_sweep_max_filters_out_larger_sweeps():
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        make_bar(8, 0, 1.1021, 1.1025, 1.1018, 1.1022),
        make_bar(8, 5, 1.1020, 1.1027, 1.1017, 1.1018),
        make_bar(8, 25, 1.1021, 1.1027, 1.1018, 1.1019),
        make_bar(8, 30, 1.1017, 1.1019, 1.1012, 1.1013),
    ]

    cfg = default_cfg() | {"SWEEP_MAX_PIPS": 6.9}
    trades = generate_trades_for_day(bars, levels, cfg)

    assert trades == []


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
