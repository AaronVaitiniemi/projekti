from __future__ import annotations

from dataclasses import dataclass

from live.risk import RiskCalculator, pip_size_for_symbol


@dataclass
class DummySymbolInfo:
    trade_tick_value: float
    trade_tick_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    point: float
    trade_contract_size: float = 100000.0


@dataclass
class DummyTick:
    bid: float
    ask: float


def test_pip_size_for_symbol() -> None:
    assert pip_size_for_symbol("USDJPY") == 0.01
    assert pip_size_for_symbol("EURUSD") == 0.0001


def test_risk_calculator_lot_rounding() -> None:
    symbol_info = DummySymbolInfo(
        trade_tick_value=1.0,
        trade_tick_size=0.0001,
        volume_min=0.01,
        volume_max=5.0,
        volume_step=0.01,
        point=0.0001,
    )
    tick = DummyTick(bid=1.1000, ask=1.1002)
    calc = RiskCalculator(symbol_info, tick, risk_fraction=0.01, pip_size=0.0001)
    sizing = calc.compute_lots(equity=10000.0, entry=1.1000, sl=1.0980, symbol="EURUSD", side="BUY")
    assert sizing is not None
    assert sizing.lots >= symbol_info.volume_min
    assert round(sizing.lots % symbol_info.volume_step, 6) == 0.0
