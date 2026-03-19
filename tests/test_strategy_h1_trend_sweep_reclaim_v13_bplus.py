from datetime import datetime

from pytest import approx

from src.strategy_h1_trend_sweep_reclaim_v13_bplus import (
    V13_BPLUS_STATE,
    generate_trades_for_day_v13,
    v13_last_diag,
)
from src.trading_types import BarRecord


def make_m5_bar(hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    timestamp = datetime(2025, 1, 1, hour, minute)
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


def _base_cfg(symbol: str) -> dict:
    return {
        "SYMBOL": symbol,
        "PIP_SIZE": "0.0001",
        "H1_EMA_PERIOD": 2,
        "H1_ATR_PERIOD": 2,
        "EMA_SLOPE_LOOKBACK_H1": 1,
        "MIN_TREND_DIST_ATR": 0.1,
        "COOLDOWN_H1_BARS": 0,
        "MAX_TRADES_PER_DAY": 1,
        "M5_LOOKBACK_BARS": 6,
        "SWEEP_BUFFER_PIPS": 0.0,
        "RECLAIM_MODE": "close",
        "ENTRY_MODE": "market",
        "MAX_ENTRY_DELAY_BARS": 3,
        "TP_R": 2.0,
        "MIN_SL_PIPS": 6.0,
        "MAX_SL_PIPS": 40.0,
        "SL_BUFFER_PIPS": 0.0,
        "MIN_MINUTES_BEFORE_TIME_EXIT": 60,
    }


def test_v13_bplus_builds_long_trade_on_sweep_reclaim():
    V13_BPLUS_STATE.clear()
    day_candles = [
        make_m5_bar(0, 0, 1.1000, 1.1006, 1.0994, 1.1000),
        make_m5_bar(1, 0, 1.1005, 1.1015, 1.1000, 1.1010),
        make_m5_bar(2, 0, 1.1010, 1.1020, 1.1005, 1.1015),
        make_m5_bar(2, 30, 1.1015, 1.1018, 1.1010, 1.1013),
        make_m5_bar(2, 35, 1.1013, 1.1016, 1.1010, 1.1012),
        make_m5_bar(2, 40, 1.1012, 1.1015, 1.1010, 1.1011),
        make_m5_bar(2, 45, 1.1011, 1.1014, 1.1000, 1.1005),
        make_m5_bar(2, 50, 1.1005, 1.1016, 1.1004, 1.1014),
        make_m5_bar(2, 55, 1.1014, 1.1020, 1.1012, 1.1018),
        make_m5_bar(3, 0, 1.1018, 1.1022, 1.1016, 1.1020),
    ]
    cfg = _base_cfg("TEST_LONG")

    trades = generate_trades_for_day_v13(day_candles, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_price == approx(1.1014)
    assert trade.stop_price == approx(1.1000)
    assert trade.target_price == approx(1.1042)
    assert trade.meta["entry_rule"] == "sweep_reclaim"
    assert trade.meta["m5_reference_level"] == approx(1.1010)


def test_v13_bplus_no_sweep_sets_reason():
    V13_BPLUS_STATE.clear()
    day_candles = [
        make_m5_bar(0, 0, 1.1000, 1.1006, 1.0998, 1.1002),
        make_m5_bar(1, 0, 1.1002, 1.1012, 1.1000, 1.1010),
        make_m5_bar(2, 0, 1.1010, 1.1020, 1.1009, 1.1018),
        make_m5_bar(2, 30, 1.1018, 1.1022, 1.1015, 1.1019),
        make_m5_bar(2, 35, 1.1019, 1.1023, 1.1017, 1.1020),
        make_m5_bar(2, 40, 1.1020, 1.1024, 1.1018, 1.1021),
        make_m5_bar(2, 45, 1.1021, 1.1025, 1.1019, 1.1022),
        make_m5_bar(2, 50, 1.1022, 1.1026, 1.1020, 1.1023),
        make_m5_bar(2, 55, 1.1023, 1.1027, 1.1021, 1.1024),
        make_m5_bar(3, 0, 1.1024, 1.1028, 1.1022, 1.1025),
    ]
    cfg = _base_cfg("TEST_NONE")

    trades = generate_trades_for_day_v13(day_candles, levels={}, cfg=cfg)

    assert trades == []
    reason, _meta = v13_last_diag("TEST_NONE")
    assert reason == "no_sweep"



def test_v13_bplus_replaces_same_timestamp_m5_bar():
    V13_BPLUS_STATE.clear()
    cfg = _base_cfg("TEST_REPLACE")
    first_batch = [
        make_m5_bar(0, 0, 1.1000, 1.1006, 1.0994, 1.1000),
        make_m5_bar(1, 0, 1.1005, 1.1015, 1.1000, 1.1010),
    ]
    generate_trades_for_day_v13(first_batch, levels={}, cfg=cfg)

    replacement = make_m5_bar(1, 0, 1.1005, 1.1015, 1.1000, 1.1025)
    second_batch = [
        make_m5_bar(0, 55, 1.1004, 1.1008, 1.1002, 1.1006),
        replacement,
    ]
    generate_trades_for_day_v13(second_batch, levels={}, cfg=cfg)

    state = V13_BPLUS_STATE["TEST_REPLACE"]
    assert len(state["m5_bars"]) == 2
    assert state["m5_bars"][-1].close == replacement.close


def test_v13_bplus_max_signal_age_blocks_old_entry():
    V13_BPLUS_STATE.clear()
    cfg = _base_cfg("TEST_AGE")
    cfg["MAX_SIGNAL_AGE_MINUTES"] = 3
    cfg["MAX_ENTRY_DELAY_BARS"] = 1
    day_candles = [
        make_m5_bar(0, 0, 1.1000, 1.1006, 1.0994, 1.1000),
        make_m5_bar(1, 0, 1.1005, 1.1015, 1.1000, 1.1010),
        make_m5_bar(2, 0, 1.1010, 1.1020, 1.1005, 1.1015),
        make_m5_bar(2, 30, 1.1015, 1.1018, 1.1010, 1.1013),
        make_m5_bar(2, 35, 1.1013, 1.1016, 1.1010, 1.1012),
        make_m5_bar(2, 40, 1.1012, 1.1015, 1.1010, 1.1011),
        make_m5_bar(2, 45, 1.1011, 1.1014, 1.1000, 1.1005),
        make_m5_bar(2, 50, 1.1005, 1.1016, 1.1004, 1.1014),
        make_m5_bar(2, 55, 1.1014, 1.1020, 1.1012, 1.1018),
        make_m5_bar(3, 0, 1.1018, 1.1022, 1.1016, 1.1020),
    ]

    trades = generate_trades_for_day_v13(day_candles, levels={}, cfg=cfg)

    assert trades == []
    state = V13_BPLUS_STATE["TEST_AGE"]
    assert state.get("entry_too_late_hit") is True
