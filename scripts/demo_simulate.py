"""Manual runner that prints how the execution layer resolves SL/TP per candle."""

from __future__ import annotations

from datetime import datetime

from src.execution import simulate_trade
from src.trading_types import BarRecord, Trade


def make_bar(hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
    return BarRecord(
        timestamp=datetime(2025, 11, 10, hour, minute),
        open=open_,
        high=high,
        low=low,
        close=close,
        tick_volume=1.0,
        volume=1.0,
        spread=0.0002,
    )


def _print_sequence(bars: list[BarRecord]) -> None:
    for bar in bars:
        print(
            f"    {bar.timestamp.time()}  open={bar.open:.5f} high={bar.high:.5f} "
            f"low={bar.low:.5f} close={bar.close:.5f} spread={bar.spread:.5f}"
        )


def _run(name: str, trade: Trade, bars: list[BarRecord]) -> None:
    exit_time, exit_price, exit_reason = simulate_trade(trade, bars, {})
    print(f"\n{name}")
    print(f"  entry: {trade.direction} @ {trade.entry_price:.5f} ({trade.entry_time.time()})")
    _print_sequence(bars)
    print("  exit:", exit_reason, exit_time and exit_time.time(), exit_price)


def main() -> None:
    scenarios = [
        (
            "Long SL only",
            Trade(
                direction="long",
                entry_time=datetime(2025, 11, 10, 7, 0),
                entry_price=1.1000,
                stop_price=1.0990,
                target_price=1.1020,
                meta={},
            ),
            [make_bar(7, 5, 1.1000, 1.1006, 1.0988, 1.0995)],
        ),
        (
            "Long TP only",
            Trade(
                direction="long",
                entry_time=datetime(2025, 11, 10, 7, 0),
                entry_price=1.1000,
                stop_price=1.0990,
                target_price=1.1018,
                meta={},
            ),
            [make_bar(7, 5, 1.1002, 1.1022, 1.1001, 1.1020)],
        ),
        (
            "Ambiguous long (SL first)",
            Trade(
                direction="long",
                entry_time=datetime(2025, 11, 10, 7, 0),
                entry_price=1.1000,
                stop_price=1.0992,
                target_price=1.1008,
                meta={},
            ),
            [make_bar(7, 5, 1.1000, 1.1010, 1.0990, 1.1002)],
        ),
        (
            "Ambiguous short (SL first)",
            Trade(
                direction="short",
                entry_time=datetime(2025, 11, 10, 7, 0),
                entry_price=1.1000,
                stop_price=1.1015,
                target_price=1.0995,
                meta={},
            ),
            [make_bar(7, 5, 1.1013, 1.1016, 1.0994, 1.1010)],
        ),
        (
            "Short time exit",
            Trade(
                direction="short",
                entry_time=datetime(2025, 11, 10, 7, 0),
                entry_price=1.1000,
                stop_price=1.1015,
                target_price=1.0985,
                meta={},
            ),
            [
                make_bar(7, 5, 1.1001, 1.1006, 1.0999, 1.1000),
                make_bar(7, 10, 1.1000, 1.1007, 1.0998, 1.1002),
            ],
        ),
    ]

    for name, trade, bars in scenarios:
        _run(name, trade, bars)


if __name__ == "__main__":
    main()
