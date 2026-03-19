from datetime import date, datetime

from src.sessions import ASIAN_SESSION, LONDON_SESSION, TRADE_WINDOW, candles_in_window, summarize_session
from src.trading_types import BarRecord


def make_bar(hour: int, minute: int, low: float, high: float) -> BarRecord:
    timestamp = datetime(2025, 11, 10, hour, minute)
    return BarRecord(
        timestamp=timestamp,
        open=(low + high) / 2,
        high=high,
        low=low,
        close=high,
        tick_volume=1.0,
        volume=1.0,
        spread=0.0001,
    )


def test_summarize_session_aggregates_asian_window():
    bars = [
        make_bar(0, 0, 1.1000, 1.1010),
        make_bar(5, 45, 1.0990, 1.1020),
        make_bar(7, 0, 1.0950, 1.0960),
    ]

    summary = summarize_session(date(2025, 11, 10), bars, ASIAN_SESSION)

    assert summary is not None
    assert summary.candle_count == 2
    assert summary.high == 1.1020
    assert summary.low == 1.0990
    expected_pips = (1.1020 - 1.0990) / 0.0001
    assert summary.range_pips == expected_pips


def test_summarize_session_returns_none_when_no_candles():
    assert summarize_session(date(2025, 11, 10), [], ASIAN_SESSION) is None


def test_candles_in_window_filters_by_session():
    bars = [
        make_bar(0, 5, 1.1000, 1.1010),
        make_bar(8, 0, 1.0950, 1.0960),
        make_bar(23, 50, 1.1100, 1.1110),
    ]

    assert len(candles_in_window(bars, ASIAN_SESSION)) == 1
    assert len(candles_in_window(bars, LONDON_SESSION)) == 1


def test_trade_window_starts_at_0800():
    bars = [
        make_bar(7, 55, 1.0990, 1.1000),  # before start
        make_bar(8, 0, 1.1000, 1.1010),   # at start
        make_bar(9, 0, 1.1020, 1.1030),   # inside window
        make_bar(10, 0, 1.1030, 1.1040),  # at end, excluded
    ]

    filtered = candles_in_window(bars, TRADE_WINDOW)
    assert len(filtered) == 2
    assert filtered[0].timestamp.hour == 8 and filtered[0].timestamp.minute == 0
    assert filtered[1].timestamp.hour == 9 and filtered[1].timestamp.minute == 0
