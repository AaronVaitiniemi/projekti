from datetime import datetime

from pytest import approx

from src.strategy_london_continuation_v9 import generate_trades_for_day_v9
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


def test_v9_long_breakout_pullback_continuation_trade():
    bars = [
        make_bar(8, 0, 1.1000, 1.1021, 1.0999, 1.1020),
        make_bar(8, 5, 1.1018, 1.10192, 1.1011, 1.1012),
        make_bar(8, 10, 1.1011, 1.1020, 1.1009, 1.1012),
    ]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 30.0,
        "C_BREAK_MIN_PIPS": 6.0,
        "C_IMPULSE_BODY_MIN_FRAC": 0.6,
        "C_PULLBACK_MAX_BARS": 3,
        "C_RETRACE_MAX_FRAC": 0.5,
        "C_TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
    }

    trades = generate_trades_for_day_v9(bars, levels, cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_price == approx(1.10192)
    assert trade.stop_price == approx(1.1011)
    assert trade.target_price == approx(1.103396)
    assert trade.meta["as_range_pips"] == approx(10.0)
    assert trade.meta["c_pullback_bars"] == 1
    assert trade.meta["minutes_from_trade_start"] == 10


def test_v9_invalidates_when_pullback_closes_back_into_asia():
    bars = [
        make_bar(8, 0, 1.1000, 1.1021, 1.0999, 1.1020),
        make_bar(8, 5, 1.1018, 1.1012, 1.0998, 1.0999),
        make_bar(8, 10, 1.1000, 1.1015, 1.0999, 1.1014),
    ]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 30.0,
        "C_BREAK_MIN_PIPS": 6.0,
        "C_IMPULSE_BODY_MIN_FRAC": 0.6,
        "C_PULLBACK_MAX_BARS": 3,
        "C_RETRACE_MAX_FRAC": 0.5,
        "C_TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
    }

    trades = generate_trades_for_day_v9(bars, levels, cfg)

    assert trades == []


def test_v9_short_uses_pip_size_and_builds_trade():
    bars = [
        make_bar(8, 0, 149.90, 149.92, 149.58, 149.60),
        make_bar(8, 5, 149.61, 149.72, 149.62, 149.70),
        make_bar(8, 10, 149.68, 149.70, 149.60, 149.65),
    ]
    levels = {"as_high": 150.00, "as_low": 149.85}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 30.0,
        "C_BREAK_MIN_PIPS": 6.0,
        "C_IMPULSE_BODY_MIN_FRAC": 0.6,
        "C_PULLBACK_MAX_BARS": 3,
        "C_RETRACE_MAX_FRAC": 0.5,
        "C_TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.01",
        "MAX_TRADES_PER_DAY": 1,
    }

    trades = generate_trades_for_day_v9(bars, levels, cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_price == approx(149.62)
    assert trade.stop_price == approx(149.72)
    assert trade.target_price == approx(149.44)
    assert trade.meta["sl_pips"] == approx(10.0)


def test_v9_htf_gate_blocks_against_bias():
    bars = [
        make_bar(8, 0, 1.1000, 1.1021, 1.0999, 1.1020),
        make_bar(8, 5, 1.1018, 1.10192, 1.1011, 1.1012),
        make_bar(8, 10, 1.1011, 1.1020, 1.1009, 1.1012),
    ]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 30.0,
        "C_BREAK_MIN_PIPS": 6.0,
        "C_IMPULSE_BODY_MIN_FRAC": 0.6,
        "C_PULLBACK_MAX_BARS": 3,
        "C_RETRACE_MAX_FRAC": 0.5,
        "C_TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "HTF_FILTER": True,
        "HTF_MODE": "gate",
        "HTF_BUFFER_PIPS": 2.0,
        "H1_BIAS_MAP": {datetime(2025, 11, 10, 7, 0): (1.0990, 1.1000)},
    }

    trades = generate_trades_for_day_v9(bars, levels, cfg)

    assert trades == []


def test_v9_htf_gate_allows_with_bias_and_sets_meta():
    bars = [
        make_bar(8, 0, 1.1000, 1.1021, 1.0999, 1.1020),
        make_bar(8, 5, 1.1018, 1.10192, 1.1011, 1.1012),
        make_bar(8, 10, 1.1011, 1.1020, 1.1009, 1.1012),
    ]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 30.0,
        "C_BREAK_MIN_PIPS": 6.0,
        "C_IMPULSE_BODY_MIN_FRAC": 0.6,
        "C_PULLBACK_MAX_BARS": 3,
        "C_RETRACE_MAX_FRAC": 0.5,
        "C_TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "HTF_FILTER": True,
        "HTF_MODE": "gate",
        "HTF_BUFFER_PIPS": 2.0,
        "H1_BIAS_MAP": {datetime(2025, 11, 10, 7, 0): (1.1005, 1.1000)},
    }

    trades = generate_trades_for_day_v9(bars, levels, cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.meta["htf_bias"] == "long"
    assert trade.meta["htf_mode"] == "gate"
    assert trade.meta["htf_buffer_pips"] == approx(2.0)


def test_v9_htf_missing_map_blocks_in_gate_allows_in_veto():
    bars = [
        make_bar(8, 0, 1.1000, 1.1021, 1.0999, 1.1020),
        make_bar(8, 5, 1.1018, 1.10192, 1.1011, 1.1012),
        make_bar(8, 10, 1.1011, 1.1020, 1.1009, 1.1012),
    ]
    levels = {"AS_high": 1.1000, "AS_low": 1.0990}
    base_cfg = {
        "AS_RANGE_MIN_PIPS": 10.0,
        "AS_RANGE_MAX_PIPS": 30.0,
        "C_BREAK_MIN_PIPS": 6.0,
        "C_IMPULSE_BODY_MIN_FRAC": 0.6,
        "C_PULLBACK_MAX_BARS": 3,
        "C_RETRACE_MAX_FRAC": 0.5,
        "C_TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "HTF_FILTER": True,
        "HTF_BUFFER_PIPS": 2.0,
    }

    gate_cfg = dict(base_cfg)
    gate_cfg["HTF_MODE"] = "gate"
    veto_cfg = dict(base_cfg)
    veto_cfg["HTF_MODE"] = "veto"

    assert generate_trades_for_day_v9(bars, levels, gate_cfg) == []
    veto_trades = generate_trades_for_day_v9(bars, levels, veto_cfg)
    assert len(veto_trades) == 1
    assert veto_trades[0].meta["htf_bias"] == "neutral"
