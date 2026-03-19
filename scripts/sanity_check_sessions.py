"""Tool to verify the session chopping on the dev sample."""

from __future__ import annotations

import sys
from pathlib import Path
from datetime import date

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.data_service import group_bars_by_london_date, load_bars

from src.sessions import ASIAN_SESSION, LONDON_SESSION, candles_in_window, summarize_session


def print_session_breakdown(trade_date, bars):
    asia = summarize_session(trade_date, bars, ASIAN_SESSION)
    london_count = len(candles_in_window(bars, LONDON_SESSION))
    print(f"Date {trade_date.isoformat()}")
    if asia:
        print(f"  Asia candles: {asia.candle_count}")
        print(f"  AS_high: {asia.high:.5f}")
        print(f"  AS_low: {asia.low:.5f}")
        print(f"  AS_range_pips: {asia.range_pips:.1f}")
    else:
        print("  Asia session: no candles")
    print(f"  London candles: {london_count}\n")


def main() -> None:
    # Use the file you want to validate:
    # If you already merged your 2016 M5 data into dev, keep this.
    # Otherwise point this to your new 2016 file.
    data_file = BASE_DIR / "data" / "EURUSD_M5_full.csv"


    print("Using file:", data_file)
    print("Exists:", data_file.exists())
    print("Size bytes:", data_file.stat().st_size if data_file.exists() else 0)

    if data_file.exists():
        with data_file.open("r", encoding="utf-8") as f:
            for _ in range(5):
                print(f.readline().rstrip("\n"))
    print()

    bars = load_bars(data_file)
    grouped = group_bars_by_london_date(bars)




    all_dates = sorted(grouped.keys())
    if not all_dates:
        raise SystemExit(f"No bars loaded from {data_file}")

    print(f"Loaded {len(all_dates)} trading dates")
    print(f"Date range: {all_dates[0].isoformat()} -> {all_dates[-1].isoformat()}\n")

    # UK DST sanity checks (Europe/London)
    # 2016 DST start: Sun 2016-03-27 (so compare Fri before vs Mon after)
    # 2016 DST end:   Sun 2016-10-30 (compare Fri before vs Mon after)
    dst_dates = [
        "2016-03-25",  # before DST start
        "2016-03-28",  # after DST start
        "2016-10-28",  # before DST end (may be missing if your data ends in Sep)
        "2016-10-31",  # after DST end (may be missing if your data ends in Sep)
    ]

    for s in dst_dates:
        d = date.fromisoformat(s)
        if d in grouped:
            print_session_breakdown(d, grouped[d])
        else:
            print(f"Date {s}: not in dataset ({data_file.name})\n")


if __name__ == "__main__":
    main()
