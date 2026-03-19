"""Sanity check for Strategy v4 London momentum pullback continuation."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_london_momentum_pullback_v4 import generate_trades_for_day


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "IMPULSE_MIN_PIPS": 5.0,
        "IMPULSE_BODY_MIN_FRAC": 0.6,
        "MAX_PULLBACK_BARS": 3,
        "PULLBACK_FRAC": 0.5,
        "ENTRY_CONFIRM_BARS": 1,
        "SL_BUFFER_PIPS": 2.0,
        "TP_R": 1.0,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
