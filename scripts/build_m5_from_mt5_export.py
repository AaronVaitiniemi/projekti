import pandas as pd
from pathlib import Path

TICKS_PATH = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_202602020000_202602202359.csv")
OUT_PATH   = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_M5_mt5_20260202_20260220.csv")

END_AT = pd.Timestamp("2026-12-31 23:59:59+00:00")
CHUNKSIZE = 2_000_000

def parse_dt(date_s: pd.Series, time_s: pd.Series) -> pd.Series:
    s = date_s.astype(str) + " " + time_s.astype(str)

    # Try milliseconds first
    dt = pd.to_datetime(s, format="%Y.%m.%d %H:%M:%S.%f", utc=True, errors="coerce")

    # Fallback: no milliseconds
    m = dt.isna()
    if m.any():
        dt2 = pd.to_datetime(s[m], format="%Y.%m.%d %H:%M:%S", utc=True, errors="coerce")
        dt.loc[m] = dt2

    return dt

def finalize_bar(bar_time: pd.Timestamp, prices: list[float], count: int) -> dict:
    o = prices[0]
    h = max(prices)
    l = min(prices)
    c = prices[-1]

    ts = bar_time.strftime("%Y-%m-%d %H:%M:%S+0000")
    return {
        "timestamp": ts,
        "bid_open": o, "bid_high": h, "bid_low": l, "bid_close": c,
        "ask_open": o, "ask_high": h, "ask_low": l, "ask_close": c,
        "mid_open": o, "mid_high": h, "mid_low": l, "mid_close": c,
        "spread_mean": 0.0, "spread_min": 0.0, "spread_max": 0.0,
        "tick_volume": float(count),
    }

def main():
    # Write header
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        OUT_PATH.unlink()

    columns = [
        "timestamp",
        "bid_open","bid_high","bid_low","bid_close",
        "ask_open","ask_high","ask_low","ask_close",
        "mid_open","mid_high","mid_low","mid_close",
        "spread_mean","spread_min","spread_max",
        "tick_volume",
    ]
    pd.DataFrame(columns=columns).to_csv(OUT_PATH, index=False)

    cur_bar_time = None
    cur_prices: list[float] = []
    cur_count = 0

    total_bars = 0

    for chunk in pd.read_csv(
        TICKS_PATH,
        sep="\t",
        engine="python",
        usecols=["<DATE>", "<TIME>", "<LAST>"],
        chunksize=CHUNKSIZE,
    ):
        chunk = chunk.rename(columns={"<LAST>": "price"})
        chunk["dt"] = parse_dt(chunk["<DATE>"], chunk["<TIME>"])

        # drop unparseable or missing price rows
        chunk = chunk.dropna(subset=["dt", "price"])

        # cut to END_AT
        chunk = chunk[chunk["dt"] <= END_AT]
        if chunk.empty:
            continue

        # ensure order inside chunk
        chunk = chunk.sort_values("dt")

        for dt, price in zip(chunk["dt"].to_list(), chunk["price"].to_list()):
            bar_time = dt.floor("5min")

            if cur_bar_time is None:
                cur_bar_time = bar_time

            if bar_time != cur_bar_time:
                # flush current bar
                row = finalize_bar(cur_bar_time, cur_prices, cur_count)
                pd.DataFrame([row]).to_csv(OUT_PATH, mode="a", header=False, index=False)
                total_bars += 1

                # start new bar
                cur_bar_time = bar_time
                cur_prices = [float(price)]
                cur_count = 1
            else:
                cur_prices.append(float(price))
                cur_count += 1

        # progress print occasionally
        if total_bars and total_bars % 20000 == 0:
            print("Bars written:", total_bars, "| last:", cur_bar_time)

    # flush last bar
    if cur_bar_time is not None and cur_prices:
        row = finalize_bar(cur_bar_time, cur_prices, cur_count)
        pd.DataFrame([row]).to_csv(OUT_PATH, mode="a", header=False, index=False)
        total_bars += 1

    print("DONE. Bars written:", total_bars)
    print("Output:", OUT_PATH)

if __name__ == "__main__":
    main()
