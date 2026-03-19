"""Sanity check for Strategy v7 volatility ratio filter."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_asian_london_v7 import generate_trades_for_day


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "AS_RANGE_MIN_PIPS": 20,
        "AS_RANGE_MAX_PIPS": 30,
        "PRIOR_DAY_RANGE_MAX_PIPS": 80.0,
        "SWEEP_BUFFER_PIPS": 2.0,
        "RECLAIM_MAX_BARS": 3,
        "RECLAIM_EXACT_BARS": 0,
        "RECLAIM_MIN_BARS": 0,
        "SWEEP_MIN_PIPS": 0.0,
        "SWEEP_MAX_PIPS": 0.0,
        "MIN_SL_PIPS": 4.0,
        "MAX_SL_PIPS": 20.0,
        "K_ASIA": 0.5,
        "K_ATR": 1.0,
        "ATR_LOOKBACK_DAYS": 14,
        "VOL_REGIME_LOOKBACK_DAYS": 60,
        "VOL_RATIO_MIN": 0.85,
        "MAX_TRADES_PER_DAY": 1,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
