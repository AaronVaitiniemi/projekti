"""Sanity check for Strategy v13 B+ H1 trend sweep reclaim continuation."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_h1_trend_sweep_reclaim_v13_bplus import generate_trades_for_day_v13


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "H1_EMA_PERIOD": 200,
        "H1_ATR_PERIOD": 14,
        "EMA_SLOPE_LOOKBACK_H1": 12,
        "MIN_TREND_DIST_ATR": 0.2,
        "COOLDOWN_H1_BARS": 6,
        "M5_LOOKBACK_BARS": 96,
        "SWEEP_BUFFER_PIPS": 0.2,
        "RECLAIM_MODE": "close",
        "ENTRY_MODE": "market",
        "MAX_ENTRY_DELAY_BARS": 12,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 6.0,
        "MAX_SL_PIPS": 40.0,
        "SL_BUFFER_PIPS": 0.2,
        "MIN_MINUTES_BEFORE_TIME_EXIT": 60,
        "MAX_TRADES_PER_DAY": 1,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day_v13)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
