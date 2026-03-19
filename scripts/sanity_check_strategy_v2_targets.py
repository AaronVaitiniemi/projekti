from datetime import datetime

from src.strategy_asian_london_v2 import generate_trades_for_day
from src.trading_types import BarRecord


def _make_bar(hour: int, minute: int, open_: float, high: float, low: float, close: float) -> BarRecord:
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


def _default_cfg() -> dict:
    return {
        "SWEEP_BUFFER_PIPS": 2,
        "RECLAIM_MAX_BARS": 3,
        "AS_RANGE_MIN_PIPS": 20,
        "AS_RANGE_MAX_PIPS": 30,
        "MIN_ENTRY_MINUTES_FROM_TRADE_START": 30,
    }


def _check_long_target() -> None:
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        _make_bar(8, 0, 1.1002, 1.1004, 1.0997, 1.1001),
        _make_bar(8, 5, 1.1003, 1.1006, 1.1001, 1.1005),
        _make_bar(8, 25, 1.1001, 1.1004, 1.0997, 1.1002),
        _make_bar(8, 30, 1.1003, 1.1006, 1.1001, 1.1005),
    ]

    trades = generate_trades_for_day(bars, levels, _default_cfg())
    if len(trades) != 1 or trades[0].target_price != levels["AS_high"]:
        raise SystemExit("Sanity check failed: long target is not AS_high.")


def _check_short_target() -> None:
    levels = {"AS_low": 1.1000, "AS_high": 1.1020}
    bars = [
        _make_bar(8, 0, 1.1021, 1.1025, 1.1018, 1.1022),
        _make_bar(8, 5, 1.1020, 1.1027, 1.1017, 1.1018),
        _make_bar(8, 25, 1.1021, 1.1027, 1.1018, 1.1019),
        _make_bar(8, 30, 1.1017, 1.1019, 1.1012, 1.1013),
    ]

    trades = generate_trades_for_day(bars, levels, _default_cfg())
    if len(trades) != 1 or trades[0].target_price != levels["AS_low"]:
        raise SystemExit("Sanity check failed: short target is not AS_low.")


def main() -> None:
    _check_long_target()
    _check_short_target()
    print("Sanity checks passed for strategy v2 targets.")


if __name__ == "__main__":
    main()
