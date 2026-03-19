from datetime import datetime

from pytest import approx

from src.strategy_h1_trend_sweep_reclaim_v13 import V13_STATE, generate_trades_for_day_v13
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
        "MAX_ENTRY_DELAY_BARS": 3,
        "TP_R": 2.0,
        "MIN_SL_PIPS": 6.0,
        "MAX_SL_PIPS": 40.0,
        "SL_BUFFER_PIPS": 0.0,
        "MIN_MINUTES_BEFORE_TIME_EXIT": 60,
    }


def test_v13_builds_long_trade_on_sweep_reclaim():
    V13_STATE.clear()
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


def test_v13_builds_short_trade_on_sweep_reclaim():
    V13_STATE.clear()
    day_candles = [
        make_m5_bar(0, 0, 1.1055, 1.1060, 1.1050, 1.1050),
        make_m5_bar(1, 0, 1.1050, 1.1052, 1.1040, 1.1040),
        make_m5_bar(2, 0, 1.1040, 1.1045, 1.1030, 1.1035),
        make_m5_bar(2, 30, 1.1035, 1.1040, 1.1032, 1.1036),
        make_m5_bar(2, 35, 1.1036, 1.1040, 1.1030, 1.1034),
        make_m5_bar(2, 40, 1.1034, 1.1042, 1.1031, 1.1033),
        make_m5_bar(2, 45, 1.1033, 1.1055, 1.1030, 1.1050),
        make_m5_bar(2, 50, 1.1050, 1.1051, 1.1034, 1.1035),
        make_m5_bar(2, 55, 1.1035, 1.1038, 1.1028, 1.1030),
        make_m5_bar(3, 0, 1.1030, 1.1034, 1.1025, 1.1028),
    ]
    cfg = _base_cfg("TEST_SHORT")

    trades = generate_trades_for_day_v13(day_candles, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_price == approx(1.1035)
    assert trade.stop_price == approx(1.1055)
    assert trade.target_price == approx(1.0995)
    assert trade.meta["entry_rule"] == "sweep_reclaim"
    assert trade.meta["m5_reference_level"] == approx(1.1042)
