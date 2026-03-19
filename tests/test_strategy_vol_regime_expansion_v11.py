from datetime import datetime

from pytest import approx

from src.strategy_vol_regime_expansion_v11 import generate_trades_for_day_v11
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


def _base_cfg() -> dict:
    return {
        "ATR_PERIOD": 2,
        "K_ATR_EXPANSION": 1.4,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 40.0,
        "MAX_TRADES_PER_DAY": 1,
        "PIP_SIZE": "0.0001",
    }


def _sample_bars() -> list[BarRecord]:
    return [
        make_bar(8, 0, 1.1000, 1.1006, 1.0998, 1.1002),
        make_bar(8, 5, 1.1002, 1.1022, 1.1000, 1.1020),
        make_bar(8, 10, 1.1018, 1.1024, 1.1015, 1.1021),
    ]


def test_v11_requires_atr_history_before_trading():
    bars = [
        make_bar(8, 0, 1.1000, 1.1006, 1.0998, 1.1002),
        make_bar(8, 5, 1.1002, 1.1022, 1.1000, 1.1020),
    ]
    cfg = _base_cfg()
    cfg["ATR_PERIOD"] = 3

    trades = generate_trades_for_day_v11(bars, levels={}, cfg=cfg)

    assert trades == []


def test_v11_builds_long_trade_on_first_valid_impulse_and_break():
    bars = _sample_bars()
    cfg = _base_cfg()

    trades = generate_trades_for_day_v11(bars, levels={}, cfg=cfg)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.direction == "long"
    assert trade.entry_price == approx(1.1022)
    assert trade.stop_price == approx(1.1000)
    assert trade.target_price == approx(1.10616)
    assert trade.meta["atr_value"] == approx(0.0015)
    assert trade.meta["k_atr_expansion"] == approx(1.4)
    assert trade.meta["sl_pips"] == approx(22.0)
    assert trade.meta["htf_bias"] == "neutral"


def test_v11_htf_gate_blocks_against_bias():
    bars = _sample_bars()
    cfg = _base_cfg()
    cfg["HTF_FILTER"] = True
    cfg["HTF_MODE"] = "gate"
    cfg["HTF_BUFFER_PIPS"] = 2.0
    cfg["H1_BIAS_MAP"] = {datetime(2025, 11, 10, 7, 0): (1.1000, 1.1010)}

    trades = generate_trades_for_day_v11(bars, levels={}, cfg=cfg)

    assert trades == []


def test_v11_htf_veto_allows_with_bias_meta():
    bars = _sample_bars()
    cfg = _base_cfg()
    cfg["HTF_FILTER"] = True
    cfg["HTF_MODE"] = "veto"
    cfg["HTF_BUFFER_PIPS"] = 2.0
    cfg["H1_BIAS_MAP"] = {datetime(2025, 11, 10, 7, 0): (1.1020, 1.1010)}

    trades = generate_trades_for_day_v11(bars, levels={}, cfg=cfg)

    assert len(trades) == 1
    assert trades[0].meta["htf_bias"] == "long"
