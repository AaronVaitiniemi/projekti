"""Sanity check for Strategy v10 NY momentum pullback."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.backtester import backtest_dataset
from src.strategy_ny_momentum_pullback_v10 import generate_trades_for_day_v10


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    cfg = {
        "NY_IMPULSE_MIN_PIPS": 8.0,
        "NY_IMPULSE_BODY_MIN_FRAC": 0.6,
        "NY_LOOKBACK_BARS": 6,
        "NY_PULLBACK_MAX_BARS": 4,
        "NY_PULLBACK_FRAC_MAX": 0.55,
        "NY_ENTRY_CONFIRM_BARS": 1,
        "TP_R": 1.8,
        "MIN_SL_PIPS": 8.0,
        "MAX_SL_PIPS": 35.0,
        "MAX_TRADES_PER_DAY": 1,
    }

    results, start, end = backtest_dataset(data_file, cfg, trade_generator=generate_trades_for_day_v10)
    print(f"Loaded {len(results)} trades from {data_file.name}")
    if start and end:
        print(f"Date range: {start.isoformat()} -> {end.isoformat()}")
    for trade in results[:5]:
        print(trade)


if __name__ == "__main__":
    main()
