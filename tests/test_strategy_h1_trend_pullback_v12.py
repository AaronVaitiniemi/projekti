from datetime import datetime

from pytest import approx
<<<<<<< HEAD
=======
import pytest

pytestmark = pytest.mark.skip(reason="v12 deprecated; kept only for historical reference")
>>>>>>> 832159dca6bc07fe4b77c373b51f9e702d4822ce

from src.strategy_h1_trend_pullback_v12 import generate_trades_for_day_v12
from src.timeframes import OHLC, ema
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


def _base_cfg() -> dict:
    return {
        "H1_EMA_PERIOD": 2,
        "H1_PULLBACK_MIN_CANDLES": 2,
        "TP_R": 2.0,
        "MIN_SL_PIPS": 15.0,
        "MAX_SL_PIPS": 200.0,
        "MAX_TRADES_PER_DAY": 1,
        "PIP_SIZE": "0.0001",
    }


def _h1_context(h1_bars: list[OHLC], ema_period: int) -> dict:
    return {
        "H1_BARS": h1_bars,
        "H1_EMA_VALUES": ema([bar.close for bar in h1_bars], ema_period),
        "H1_INDEX": {bar.timestamp: idx for idx, bar in enumerate(h1_bars)},
    }


def test_v12_builds_long_trade_on_h1_pullback_break():
    h1_bars = [
        OHLC(datetime(2025, 1, 1, 1, 0), 1.1010, 1.1020, 1.0990, 1.1000),
        OHLC(datetime(2025, 1, 1, 2, 0), 1.1070, 1.1080, 1.1040, 1.1050),
    ]
    day_candles = [
        make_m5_bar(3, 0, 1.1055, 1.1060, 1.1050, 1.1058),
        make_m5_bar(3, 5, 1.1058, 1.1070, 1.1055, 1.1065),
    ]
    cfg = _base_cfg()
    cfg.update(_h1_context(h1_bars, cfg["H1_EMA_PERIOD"]))

    trades = generate_trades_for_day_v12(day_candles, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_price == approx(1.1060)
    assert trade.stop_price == approx(1.0990)
    assert trade.target_price == approx(1.1200)
    assert trade.meta["h1_trend"] == "long"
    assert trade.meta["h1_pullback_candles"] == 2
    assert trade.meta["sl_pips"] == approx(70.0)


def test_v12_requires_bearish_pullback_for_long_trend():
    h1_bars = [
        OHLC(datetime(2025, 1, 1, 1, 0), 1.1010, 1.1020, 1.0990, 1.1000),
        OHLC(datetime(2025, 1, 1, 2, 0), 1.1030, 1.1060, 1.1020, 1.1050),
    ]
    day_candles = [
        make_m5_bar(3, 0, 1.1055, 1.1060, 1.1050, 1.1058),
        make_m5_bar(3, 5, 1.1058, 1.1070, 1.1055, 1.1065),
    ]
    cfg = _base_cfg()
    cfg.update(_h1_context(h1_bars, cfg["H1_EMA_PERIOD"]))

    trades = generate_trades_for_day_v12(day_candles, levels={}, cfg=cfg)

    assert trades == []


def test_v12_builds_short_trade_on_h1_pullback_break():
    h1_bars = [
        OHLC(datetime(2025, 1, 1, 1, 0), 1.1040, 1.1060, 1.1030, 1.1050),
        OHLC(datetime(2025, 1, 1, 2, 0), 1.0980, 1.1010, 1.0970, 1.1000),
    ]
    day_candles = [
        make_m5_bar(3, 0, 1.0998, 1.1005, 1.0995, 1.1000),
        make_m5_bar(3, 5, 1.1000, 1.1002, 1.0980, 1.0985),
    ]
    cfg = _base_cfg()
    cfg.update(_h1_context(h1_bars, cfg["H1_EMA_PERIOD"]))

    trades = generate_trades_for_day_v12(day_candles, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "short"
    assert trade.entry_price == approx(1.0995)
    assert trade.stop_price == approx(1.1060)
    assert trade.target_price == approx(1.0865)
    assert trade.meta["h1_trend"] == "short"
    assert trade.meta["h1_pullback_candles"] == 2
