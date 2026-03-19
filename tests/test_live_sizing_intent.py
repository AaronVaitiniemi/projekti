from __future__ import annotations

from dataclasses import dataclass

from live.risk import RiskCalculator


@dataclass
class DummySymbolInfo:
    trade_tick_value: float = 1.0
    trade_tick_size: float = 0.0001
    volume_min: float = 0.01
    volume_max: float = 5.0
    volume_step: float = 0.01
    point: float = 0.0001


@dataclass
class DummyTick:
    bid: float = 1.1000
    ask: float = 1.1002


def test_compute_lots_from_intent_entry() -> None:
    symbol_info = DummySymbolInfo()
    tick = DummyTick()
    calc = RiskCalculator(symbol_info, tick, risk_fraction=0.01, pip_size=0.0001)

    intent = {"entry": 1.1002, "sl": 1.0982, "side": "BUY", "symbol": "EURUSD"}
    sizing = calc.compute_lots(
        equity=10000.0,
        entry=intent["entry"],
        sl=intent["sl"],
        symbol=intent["symbol"],
        side=intent["side"],
    )
    assert sizing is not None
    assert sizing.lots >= symbol_info.volume_min
