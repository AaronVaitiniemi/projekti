"""Sanity check for Strategy v5 micro-range fade."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_micro_range_fade_v5 import generate_trades_for_day


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "MICRO_LOOKBACK_BARS": 3,
        "MICRO_RANGE_MIN_PIPS": 2.0,
        "MICRO_RANGE_MAX_PIPS": 10.0,
        "SWEEP_PIPS": 1.0,
        "MICRO_RECLAIM_BARS": 2,
        "SL_BUFFER_PIPS": 2.0,
        "TP_R": 1.0,
        "COOLDOWN_BARS": 2,
        "MAX_TRADES_PER_DAY": 2,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
