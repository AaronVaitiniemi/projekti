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
    trade_contract_size: float = 100000.0


@dataclass
class DummyTick:
    bid: float
    ask: float


def test_lot_sizing_stable_with_same_entry_ref() -> None:
    symbol_info = DummySymbolInfo()
    entry_ref = 1.2000
    sl = 1.1980

    tick_a = DummyTick(bid=1.1998, ask=1.2002)
    tick_b = DummyTick(bid=1.1996, ask=1.2004)

    calc_a = RiskCalculator(symbol_info, tick_a, risk_fraction=0.0075, pip_size=0.0001)
    calc_b = RiskCalculator(symbol_info, tick_b, risk_fraction=0.0075, pip_size=0.0001)

    sizing_a = calc_a.compute_lots(100000.0, entry_ref, sl, symbol="GBPUSD", side="BUY")
    sizing_b = calc_b.compute_lots(100000.0, entry_ref, sl, symbol="GBPUSD", side="BUY")

    assert sizing_a is not None and sizing_b is not None
    assert sizing_a.lots == sizing_b.lots
