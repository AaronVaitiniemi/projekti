from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from pytest import approx

from src.opening_range_analytics import compute_opening_range_features
from src.trading_types import BarRecord

LONDON_TZ = ZoneInfo("Europe/London")


def make_bar(day: date, hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    timestamp = datetime(day.year, day.month, day.day, hour, minute, tzinfo=LONDON_TZ)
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


def test_opening_range_boundaries_and_mfe():
    start_day = date(2025, 10, 1)
    target_day = date(2025, 10, 21)

    days: list[tuple[date, list[BarRecord]]] = []
    for i in range(20):
        d = date(start_day.year, start_day.month, start_day.day + i)
        days.append((d, [make_bar(d, 0, 0, 1.1000, 1.1010, 1.1000, 1.1005)]))

    target_bars = [
        make_bar(target_day, 8, 0, 1.1002, 1.1004, 1.1000, 1.1002),
        make_bar(target_day, 8, 5, 1.1002, 1.1006, 1.1001, 1.1003),
        make_bar(target_day, 8, 10, 1.1003, 1.1005, 1.1002, 1.1004),
        make_bar(target_day, 8, 15, 1.1004, 1.1020, 1.1003, 1.1010),
        make_bar(target_day, 8, 20, 1.1010, 1.1009, 1.0995, 1.0997),
    ]
    days.append((target_day, target_bars))

    features = compute_opening_range_features(days, target_day, or_minutes=15)
    assert features is not None
    assert features["or_high"] == approx(1.1006)
    assert features["or_low"] == approx(1.1000)
    assert features["mfe_up_pips"] == approx(14.0)
    assert features["mfe_dn_pips"] == approx(5.0)
    assert features["time_to_break_min"] == 0
    assert features["both_sides_broke"] is True
    assert features["first_break_side"] == "up"
    assert features["max_close_outside_pips"] == approx(4.0)
