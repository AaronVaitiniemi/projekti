"""Sanity check for Strategy v12 H1 trend pullback continuation."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_h1_trend_pullback_v12 import generate_trades_for_day_v12


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "H1_EMA_PERIOD": 200,
        "H1_PULLBACK_MIN_CANDLES": 2,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 15.0,
        "MAX_SL_PIPS": 200.0,
        "MAX_TRADES_PER_DAY": 1,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day_v12)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
