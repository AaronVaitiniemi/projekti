from datetime import datetime, timezone

from pytest import approx

from src.strategy_ny_momentum_pullback_v10 import generate_trades_for_day_v10
from src.trading_types import BarRecord


def make_bar_utc(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    open_: float,
    high: float,
    low: float,
    close: float,
) -> BarRecord:
    timestamp = datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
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


def test_v10_winter_long_pullback_continuation_trade():
    bars = [
        make_bar_utc(2025, 1, 15, 13, 20, 1.0990, 1.0992, 1.0988, 1.0991),
        make_bar_utc(2025, 1, 15, 13, 30, 1.0998, 1.1014, 1.0997, 1.1011),
        make_bar_utc(2025, 1, 15, 13, 35, 1.1011, 1.1015, 1.1004, 1.1008),
        make_bar_utc(2025, 1, 15, 13, 40, 1.1009, 1.1016, 1.1007, 1.1013),
    ]
    cfg = {
        "PIP_SIZE": "0.0001",
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "MAX_TRADES_PER_DAY": 1,
    }

    trades = generate_trades_for_day_v10(bars, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_price == approx(1.1015)
    assert trade.stop_price == approx(1.1004)
    assert trade.target_price == approx(1.10348)
    assert trade.meta["impulse_range_pips"] == approx(17.0)
    assert trade.meta["retrace_frac"] == approx((1.1011 - 1.1004) / (1.1011 - 1.0998))
    assert trade.meta["sl_pips"] == approx(11.0)
    assert trade.meta["tp_r"] == approx(1.8)


def test_v10_summer_window_is_dst_safe_and_can_short():
    bars = [
        make_bar_utc(2025, 7, 15, 12, 30, 1.2008, 1.2010, 1.1998, 1.1999),
        make_bar_utc(2025, 7, 15, 12, 35, 1.1999, 1.20035, 1.1993, 1.2000),
        make_bar_utc(2025, 7, 15, 12, 40, 1.2000, 1.2001, 1.1992, 1.1994),
    ]
    cfg = {
        "PIP_SIZE": "0.0001",
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
    }

    trades = generate_trades_for_day_v10(bars, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_price == approx(1.1993)
    assert trade.stop_price == approx(1.20035)
    assert trade.target_price == approx(1.19741)


def test_v10_invalidates_when_pullback_retrace_exceeds_max():
    bars = [
        make_bar_utc(2025, 1, 15, 13, 30, 1.3000, 1.3012, 1.2999, 1.3010),
        make_bar_utc(2025, 1, 15, 13, 35, 1.3010, 1.3011, 1.3000, 1.3003),
        make_bar_utc(2025, 1, 15, 13, 40, 1.3004, 1.3013, 1.3002, 1.3011),
    ]
    cfg = {
        "PIP_SIZE": "0.0001",
        "NY_PULLBACK_FRAC_MAX": 0.55,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
    }

    trades = generate_trades_for_day_v10(bars, levels={}, cfg=cfg)

    assert trades == []


def test_v10_entry_confirm_bars_limits_break_timing():
    bars = [
        make_bar_utc(2025, 1, 15, 13, 30, 1.4000, 1.4016, 1.3999, 1.4012),
        make_bar_utc(2025, 1, 15, 13, 35, 1.4011, 1.4015, 1.4003, 1.4008),
        make_bar_utc(2025, 1, 15, 13, 40, 1.4009, 1.4014, 1.4007, 1.4010),
        make_bar_utc(2025, 1, 15, 13, 45, 1.4010, 1.4016, 1.4008, 1.4014),
    ]
    cfg = {
        "PIP_SIZE": "0.0001",
        "NY_ENTRY_CONFIRM_BARS": 1,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
    }

    trades = generate_trades_for_day_v10(bars, levels={}, cfg=cfg)

    assert trades == []


def test_v10_htf_gate_blocks_against_bias():
    bars = [
        make_bar_utc(2025, 1, 15, 13, 30, 1.0998, 1.1014, 1.0997, 1.1011),
        make_bar_utc(2025, 1, 15, 13, 35, 1.1011, 1.1015, 1.1004, 1.1008),
        make_bar_utc(2025, 1, 15, 13, 40, 1.1009, 1.1016, 1.1007, 1.1013),
    ]
    cfg = {
        "PIP_SIZE": "0.0001",
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "HTF_FILTER": True,
        "HTF_MODE": "gate",
        "HTF_BUFFER_PIPS": 2.0,
        "H1_BIAS_MAP": {datetime(2025, 1, 15, 12, 0, tzinfo=timezone.utc): (1.1000, 1.1010)},
    }

    trades = generate_trades_for_day_v10(bars, levels={}, cfg=cfg)

    assert trades == []


def test_v10_htf_meta_fields_present_when_allowed():
    bars = [
        make_bar_utc(2025, 1, 15, 13, 30, 1.0998, 1.1014, 1.0997, 1.1011),
        make_bar_utc(2025, 1, 15, 13, 35, 1.1011, 1.1015, 1.1004, 1.1008),
        make_bar_utc(2025, 1, 15, 13, 40, 1.1009, 1.1016, 1.1007, 1.1013),
    ]
    cfg = {
        "PIP_SIZE": "0.0001",
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "HTF_FILTER": True,
        "HTF_MODE": "gate",
        "HTF_BUFFER_PIPS": 2.0,
        "H1_BIAS_MAP": {datetime(2025, 1, 15, 12, 0, tzinfo=timezone.utc): (1.1020, 1.1010)},
    }

    trades = generate_trades_for_day_v10(bars, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.meta["htf_bias"] == "long"
    assert trade.meta["htf_mode"] == "gate"
    assert trade.meta["ny_impulse_min_pips"] == approx(8.0)
