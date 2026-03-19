from datetime import datetime

from pytest import approx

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


def _basic_bars() -> list[BarRecord]:
    return [
        make_bar(8, 0, 1.1002, 1.1004, 1.0997, 1.1001),
        make_bar(8, 5, 1.1001, 1.1003, 1.1000, 1.1002),
        make_bar(8, 10, 1.1002, 1.1003, 1.1001, 1.1002),
    ]


def test_v7_skips_day_when_prior_range_too_large():
    bars = _basic_bars()
    levels = {"AS_high": 1.1010, "AS_low": 1.1000}
    cfg = {
        "AS_RANGE_MIN_PIPS": 5.0,
        "AS_RANGE_MAX_PIPS": 20.0,
        "PRIOR_DAY_RANGE_MAX_PIPS": 10.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
        "MIN_SL_PIPS": 2.0,
        "MAX_SL_PIPS": 20.0,
        "K_ASIA": 0.5,
        "K_ATR": 0.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
    }
    daily_state = {"prior_day_tr_pips": 15.0}

    trades = generate_trades_for_day(bars, levels, cfg, daily_state=daily_state)

    assert trades == []


def test_v7_sl_pips_respects_min_max_and_asia_range():
    bars = _basic_bars()
    cfg = {
        "AS_RANGE_MIN_PIPS": 5.0,
        "AS_RANGE_MAX_PIPS": 50.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
        "MIN_SL_PIPS": 2.0,
        "MAX_SL_PIPS": 8.0,
        "K_ASIA": 0.5,
        "K_ATR": 0.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
    }
    daily_state = {"atr_pips": 0.0}

    trades = generate_trades_for_day(bars, {"AS_high": 1.1010, "AS_low": 1.1000}, cfg, daily_state)
    assert len(trades) == 1
    trade = trades[0]
    assert trade.stop_price == approx(trade.entry_price - (5.0 * 0.0001))
    assert trade.meta["sl_pips"] == approx(5.0)

    trades = generate_trades_for_day(bars, {"AS_high": 1.1030, "AS_low": 1.1000}, cfg, daily_state)
    assert len(trades) == 1
    trade = trades[0]
    assert trade.stop_price == approx(trade.entry_price - (8.0 * 0.0001))
    assert trade.meta["sl_pips"] == approx(8.0)


def test_v7_vol_ratio_filter_blocks_trade():
    bars = _basic_bars()
    levels = {"AS_high": 1.1010, "AS_low": 1.1000}
    cfg = {
        "AS_RANGE_MIN_PIPS": 5.0,
        "AS_RANGE_MAX_PIPS": 20.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
        "MIN_SL_PIPS": 2.0,
        "MAX_SL_PIPS": 20.0,
        "K_ASIA": 0.5,
        "K_ATR": 0.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "VOL_REGIME_LOOKBACK_DAYS": 3,
        "VOL_RATIO_MIN": 0.9,
    }
    daily_state = {
        "atr_pips": 0.0,
        "adr20_pips": 5.0,
        "adr20_history_pips": [10.0, 10.0, 10.0],
    }

    trades = generate_trades_for_day(bars, levels, cfg, daily_state=daily_state)

    assert trades == []


def test_v7_vol_ratio_in_meta_when_available():
    bars = _basic_bars()
    levels = {"AS_high": 1.1010, "AS_low": 1.1000}
    cfg = {
        "AS_RANGE_MIN_PIPS": 5.0,
        "AS_RANGE_MAX_PIPS": 20.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 0,
        "MIN_SL_PIPS": 2.0,
        "MAX_SL_PIPS": 20.0,
        "K_ASIA": 0.5,
        "K_ATR": 0.0,
        "PIP_SIZE": "0.0001",
        "MAX_TRADES_PER_DAY": 1,
        "VOL_REGIME_LOOKBACK_DAYS": 3,
        "VOL_RATIO_MIN": 1.1,
    }
    daily_state = {
        "atr_pips": 0.0,
        "adr20_pips": 12.0,
        "adr20_history_pips": [10.0, 10.0, 14.0],
    }

    trades = generate_trades_for_day(bars, levels, cfg, daily_state=daily_state)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.meta["volatility_ratio"] == approx(1.2)
