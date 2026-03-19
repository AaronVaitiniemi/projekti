"""Sanity check for compare_m5_datasets helpers."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.compare_m5_datasets import (
    _combine_date_time,
    _detect_timestamp_series,
    _normalize_ohlc_columns,
)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        df = pd.DataFrame(
            {
                "Date": ["2025-01-02", "2025-01-02"],
                "Time": ["00:00:00", "00:05:00"],
                "Bid_Open": [1.2500, 1.2505],
                "Bid_High": [1.2510, 1.2512],
                "Bid_Low": [1.2490, 1.2501],
                "Bid_Close": [1.2507, 1.2509],
                "Ask_Open": [1.2502, 1.2507],
                "Ask_High": [1.2512, 1.2514],
                "Ask_Low": [1.2492, 1.2503],
                "Ask_Close": [1.2509, 1.2511],
            }
        )
        csv_path = tmp_path / "sample.csv"
        df.to_csv(csv_path, index=False)

        loaded = pd.read_csv(csv_path)
        combined = _combine_date_time(loaded, "Date", "Time")
        ts = _detect_timestamp_series(loaded)
        assert combined.iloc[0] == "2025-01-02 00:00:00"
        assert ts.notna().all()

        normalized, info = _normalize_ohlc_columns(loaded, prefer_bid=True)
        assert info["source"] == "bid"
        assert list(normalized[["open", "high", "low", "close"]].columns) == [
            "open",
            "high",
            "low",
            "close",
        ]
        assert "ask_open" in normalized.columns

    print("Sanity checks passed for compare_m5_datasets helpers.")


if __name__ == "__main__":
    main()
