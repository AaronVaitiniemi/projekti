"""Extract a date-range slice from a CSV with M5 bars."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

import os, sys
sys.path.append(os.path.dirname(__file__))

from compare_m5_datasets import _detect_timestamp_series, _normalize_timezone, _filter_range


def extract_year_slice(in_csv: Path, out_csv: Path, start: str, end: str) -> int:
    df = pd.read_csv(in_csv)
    ts = _detect_timestamp_series(df)
    ts = _normalize_timezone(ts)
    if ts.isna().all():
        raise SystemExit("Timestamp parsing failed (all values are NaT).")

    na_count = int(ts.isna().sum())
    if na_count:
        logging.warning("Dropping %d rows with invalid timestamps.", na_count)
        df = df.loc[~ts.isna()].copy()
        ts = ts.loc[~ts.isna()]

    df = df.copy()
    existing_ts_cols = [col for col in df.columns if col.lower() == "timestamp"]
    if existing_ts_cols:
        df = df.drop(columns=existing_ts_cols)
    df.insert(0, "timestamp", ts.values)

    sliced = _filter_range(df, start, end)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    sliced.to_csv(out_csv, index=False)
    return int(len(sliced))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract a date-range slice from a CSV.")
    parser.add_argument("--in_csv", required=True, help="Input CSV path.")
    parser.add_argument("--out_csv", required=True, help="Output CSV path.")
    parser.add_argument("--start", required=True, help="Start date (YYYY-MM-DD).")
    parser.add_argument("--end", required=True, help="End date (YYYY-MM-DD).")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = _parse_args()
    count = extract_year_slice(
        in_csv=Path(args.in_csv),
        out_csv=Path(args.out_csv),
        start=args.start,
        end=args.end,
    )
    logging.info("Saved %d rows to %s", count, args.out_csv)


if __name__ == "__main__":
    main()
