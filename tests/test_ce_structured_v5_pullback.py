from datetime import datetime, timedelta

from scripts import run_ce_structured_v5_pullback_continuation as v5
from src.trading_types import BarRecord


def _bar(ts: datetime, o: float, h: float, l: float, c: float) -> BarRecord:
    return BarRecord(timestamp=ts, open=o, high=h, low=l, close=c, tick_volume=0, volume=0, spread=0)


def test_impulse_window_respects_cutoff() -> None:
    start = datetime(2024, 1, 1, 8, 0, 0)
    bars = [
        _bar(start + timedelta(minutes=0), 1, 1, 1, 1),
        _bar(start + timedelta(minutes=5), 1, 1, 1, 1),
        _bar(start + timedelta(minutes=10), 1, 1, 1, 1),
        _bar(start + timedelta(minutes=15), 1, 1, 1, 1),
    ]
    window = v5._impulse_window(bars, start_idx=0, max_minutes=10)
    assert len(window) == 3
    assert window[-1].timestamp == start + timedelta(minutes=10)


def test_simulate_trade_partial_moves_to_be() -> None:
    start = datetime(2024, 1, 1, 8, 0, 0)
    bars = [
        _bar(start, 100, 101, 99.5, 100.8),
        _bar(start + timedelta(minutes=5), 100.5, 100.6, 100.0, 100.1),
    ]
    exit_time, exit_price, exit_reason, result_r = v5._simulate_trade(
        side="long",
        entry_price=100.0,
        stop_price=99.0,
        target_price=102.0,
        bars=bars,
        use_tp1_partial=True,
    )
    assert exit_reason == "sl_be"
    assert exit_price == 100.0
    assert result_r == 0.5
