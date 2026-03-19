"""Sanity check for Strategy v6 London range -> NY sweep reclaim fade."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_london_ny_v6 import generate_trades_for_day


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "AS_RANGE_MIN_PIPS": 20,
        "AS_RANGE_MAX_PIPS": 30,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "RECLAIM_EXACT_BARS": 0,
        "RECLAIM_MIN_BARS": 0,
        "SWEEP_MIN_PIPS": 0.0,
        "SWEEP_MAX_PIPS": 0.0,
        "STOP_BUFFER_PIPS": 2.0,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
