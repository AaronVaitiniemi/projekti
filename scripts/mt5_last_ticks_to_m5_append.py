import pandas as pd
from pathlib import Path

TICKS_PATH = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv")
M5_PATH    = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_M5_full.csv")

# We only want to extend your existing M5 (which currently ends 2016-09-01 20:55:00+0000)
END_AT = pd.Timestamp("2025-12-31 23:59:59+00:00")


CHUNKSIZE = 2_000_000  # you can raise/lower if needed

def read_last_m5_timestamp(m5_path: Path) -> pd.Timestamp:
    with m5_path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(size - 300_000, 0))
        tail = f.read().decode("utf-8", errors="ignore").splitlines()
    last_line = next(line for line in reversed(tail) if line.strip() and not line.startswith("timestamp,"))
    last_ts_str = last_line.split(",")[0]
    return pd.to_datetime(last_ts_str, utc=True)

def parse_dt(df: pd.DataFrame) -> pd.Series:
    # MT5 export format: 2016.02.10 and 19:00:01.612
    return pd.to_datetime(
        df["<DATE>"] + " " + df["<TIME>"],
        format="%Y.%m.%d %H:%M:%S.%f",
        utc=True
    )

def to_m5_bars(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(subset=["price"])
    df["bar_time"] = df["dt"].dt.floor("5min")

    g = df.groupby("bar_time", sort=True)

    out = pd.DataFrame({
        "timestamp": g["bar_time"].first().dt.strftime("%Y-%m-%d %H:%M:%S+0000"),
        "mid_open":  g["price"].first(),
        "mid_high":  g["price"].max(),
        "mid_low":   g["price"].min(),
        "mid_close": g["price"].last(),
        "tick_volume": g.size().astype(float),
    })

    # No bid/ask available -> mirror mid into bid/ask to keep your schema consistent
    out["bid_open"]  = out["mid_open"]
    out["bid_high"]  = out["mid_high"]
    out["bid_low"]   = out["mid_low"]
    out["bid_close"] = out["mid_close"]

    out["ask_open"]  = out["mid_open"]
    out["ask_high"]  = out["mid_high"]
    out["ask_low"]   = out["mid_low"]
    out["ask_close"] = out["mid_close"]

    out["spread_mean"] = 0.0
    out["spread_min"]  = 0.0
    out["spread_max"]  = 0.0

    return out[[
        "timestamp",
        "bid_open","bid_high","bid_low","bid_close",
        "ask_open","ask_high","ask_low","ask_close",
        "mid_open","mid_high","mid_low","mid_close",
        "spread_mean","spread_min","spread_max",
        "tick_volume"
    ]]

def main():
    last_m5 = read_last_m5_timestamp(M5_PATH)
    print("Existing M5 last:", last_m5)

    start_after = last_m5  # we append strictly after this

    buffer = pd.DataFrame(columns=["<DATE>", "<TIME>", "price"])
    last_written_bar = None
    total_appended = 0

    reader = pd.read_csv(
        TICKS_PATH,
        sep="\t",
        engine="python",
        usecols=["<DATE>", "<TIME>", "<LAST>"],
        chunksize=CHUNKSIZE,
    )

    for chunk in reader:
        chunk = chunk.rename(columns={"<LAST>": "price"})
        chunk["dt"] = parse_dt(chunk)

        # filter range early
        chunk = chunk[(chunk["dt"] > start_after) & (chunk["dt"] <= END_AT)]
        if chunk.empty:
            continue

        # combine with buffer from previous chunk so opens/closes are correct
        if not buffer.empty:
            chunk = pd.concat([buffer, chunk], ignore_index=True)
            chunk["dt"] = parse_dt(chunk)

        # We can only safely finalize bars that are fully "behind" the newest tick
        max_dt = chunk["dt"].max()
        safe_cutoff = (max_dt.floor("5min") - pd.Timedelta(minutes=5))

        finalized = chunk[chunk["dt"] <= safe_cutoff].copy()
        remainder = chunk[chunk["dt"] > safe_cutoff].copy()

        if not finalized.empty:
            m5 = to_m5_bars(finalized)

            # avoid duplicates / ensure strictly increasing bars
            m5["ts_dt"] = pd.to_datetime(m5["timestamp"], utc=True)
            m5 = m5.sort_values("ts_dt")

            if last_written_bar is None:
                # also ensure we don't re-write the last existing bar
                m5 = m5[m5["ts_dt"] > start_after]
            else:
                m5 = m5[m5["ts_dt"] > last_written_bar]

            if not m5.empty:
                last_written_bar = m5["ts_dt"].iloc[-1]
                m5 = m5.drop(columns=["ts_dt"])
                m5.to_csv(M5_PATH, mode="a", header=False, index=False)
                total_appended += len(m5)
                print("Appended:", len(m5), "| last:", last_written_bar)

        # keep remainder as buffer for next loop (usually <= 10 minutes of ticks)
        buffer = remainder[["<DATE>", "<TIME>", "price"]].copy()

    print("Done. Total appended bars:", total_appended)

if __name__ == "__main__":
    main()
