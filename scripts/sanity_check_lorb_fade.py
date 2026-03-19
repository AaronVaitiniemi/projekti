"""Sanity check for LORB fade strategy on a small sample."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.run_lorb_fade import run_backtest


def main() -> None:
    data_file = BASE_DIR / "data" / "EURUSD_M5_dev.csv"
    results = run_backtest(data_file)
    print(f"Trades: {len(results)}")
    for row in results[:5]:
        print(row)


if __name__ == "__main__":
    main()
