from __future__ import annotations

from datetime import datetime
from pathlib import Path
import pandas as pd
from tick_vault import read_tick_data, reload_config


STORE_DIR = Path("data") / "m5"
PAIR = "EURUSD"

START = datetime(2016, 1, 1)
END   = datetime(2026, 1, 1)

# Set True if you want to overwrite existing monthly files
FORCE_REBUILD = False


def month_iter(start: datetime, end: datetime):
    d = datetime(start.year, start.month, 1)
    while d < end:
        if d.month == 12:
            nxt = datetime(d.year + 1, 1, 1)
        else:
            nxt = datetime(d.year, d.month + 1, 1)
        yield d, min(nxt, end)
        d = nxt


def resample_ohlc(series: pd.Series) -> pd.DataFrame:
    return series.resample("5min").ohlc()


def build_month(df_ticks: pd.DataFrame) -> pd.DataFrame:
    """
    Input columns (TickVault): time, bid, ask, bid_volume, ask_volume
    Output: UTC timestamp string + bid/ask OHLC + spread stats + tick_volume
    """
    df = df_ticks.copy()
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("time").set_index("time")

    bid = df["bid"]
    ask = df["ask"]
    mid = (bid + ask) / 2.0
    spread = ask - bid

    bid_ohlc = resample_ohlc(bid).add_prefix("bid_")
    ask_ohlc = resample_ohlc(ask).add_prefix("ask_")
    mid_ohlc = resample_ohlc(mid).add_prefix("mid_")

    tick_volume = bid.resample("5min").size().rename("tick_volume")

    spread_stats = pd.DataFrame({
        "spread_mean": spread.resample("5min").mean(),
        "spread_min": spread.resample("5min").min(),
        "spread_max": spread.resample("5min").max(),
    })

    out = pd.concat([bid_ohlc, ask_ohlc, mid_ohlc, spread_stats, tick_volume], axis=1)

    # Fill gaps (weekends/holidays) so OHLC is continuous
    # (If you prefer leaving gaps as NaN, remove this block.)
    for col in ["bid_close", "ask_close", "mid_close"]:
        out[col] = out[col].ffill()

    # Fill OHLC where missing with close
    for prefix in ["bid_", "ask_", "mid_"]:
        out[f"{prefix}open"] = out[f"{prefix}open"].fillna(out[f"{prefix}close"])
        out[f"{prefix}high"] = out[f"{prefix}high"].fillna(out[f"{prefix}close"])
        out[f"{prefix}low"]  = out[f"{prefix}low"].fillna(out[f"{prefix}close"])

    out["tick_volume"] = out["tick_volume"].fillna(0).astype("int64")
    out[["spread_mean", "spread_min", "spread_max"]] = out[["spread_mean", "spread_min", "spread_max"]].ffill()


    out = out.reset_index().rename(columns={"time": "timestamp"})
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True).dt.strftime("%Y-%m-%d %H:%M:%S%z")

    return out


def main():
    STORE_DIR.mkdir(parents=True, exist_ok=True)

    # IMPORTANT: this must match where your TickVault data is stored
    reload_config(base_directory="./tick_vault_data")

    for s, e in month_iter(START, END):
        ym = f"{s.year:04d}-{s.month:02d}"
        out_path = STORE_DIR / f"{PAIR}_M5_{ym}.csv"

        if out_path.exists() and not FORCE_REBUILD:
            print(f"Skip {ym} (already exists)")
            continue

        print(f"\n=== {PAIR} building {ym} ({s.date()} → {e.date()}) ===")
        df_ticks = read_tick_data(PAIR, s, e, show_progress=True, strict=False)


        if df_ticks is None or len(df_ticks) == 0:
            print("No ticks found, skipping month.")
            continue

        df_m5 = build_month(df_ticks)
        df_m5.to_csv(out_path, index=False)
        print(f"Wrote {out_path} rows={len(df_m5)}")


if __name__ == "__main__":
    main()
