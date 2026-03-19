from datetime import datetime, timezone

from src.timeframes import aggregate_m5_to_h1, ema
from src.trading_types import BarRecord


def make_bar(minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    ts = datetime(2025, 1, 2, 10, minute, tzinfo=timezone.utc)
    return BarRecord(
        timestamp=ts,
        open=open_,
        high=high,
        low=low,
        close=close,
        tick_volume=1.0,
        volume=1.0,
        spread=0.0001,
    )


def test_aggregate_m5_to_h1_single_hour():
    bars = []
    for i in range(12):
        minute = i * 5
        bars.append(make_bar(minute, 1.1000 + i * 0.0001, 1.1010 + i * 0.0001, 1.0990, 1.1005 + i * 0.0001))

    h1 = aggregate_m5_to_h1(bars)
    assert len(h1) == 1
    bar = h1[0]
    assert bar.timestamp == datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc)
    assert bar.open == bars[0].open
    assert bar.close == bars[-1].close
    assert bar.high == max(b.high for b in bars)
    assert bar.low == min(b.low for b in bars)


def test_ema_length_and_initial_nones():
    values = [1, 2, 3, 4, 5]
    period = 3
    out = ema(values, period)
    assert len(out) == len(values)
    assert out[0] is None
    assert out[1] is None
    assert out[2] is not None
