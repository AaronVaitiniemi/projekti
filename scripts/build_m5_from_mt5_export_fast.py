import pandas as pd
from pathlib import Path

TICKS_PATH = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data/EURCHF_201601040000_202512312358.csv")
OUT_PATH   = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURCHF_M5_full.csv")


END_AT = pd.Timestamp("2025-12-31 23:59:59+00:00")
CHUNKSIZE = 20_000_000


def parse_dt(date_s: pd.Series, time_s: pd.Series) -> pd.Series:
    s = date_s.astype(str) + " " + time_s.astype(str)

    dt = pd.to_datetime(s, format="%Y.%m.%d %H:%M:%S.%f", utc=True, errors="coerce")

    m = dt.isna()
    if m.any():
        dt2 = pd.to_datetime(s[m], format="%Y.%m.%d %H:%M:%S", utc=True, errors="coerce")
        dt.loc[m] = dt2

    return dt


def main():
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

    total_bars = 0

    for chunk in pd.read_csv(
        TICKS_PATH,
        sep="\t",
        engine="c",
        usecols=["<DATE>", "<TIME>", "<BID>", "<ASK>"],
        chunksize=CHUNKSIZE,
    ):
        chunk["dt"] = parse_dt(chunk["<DATE>"], chunk["<TIME>"])
        chunk = chunk.dropna(subset=["dt", "<BID>", "<ASK>"])

        # numeric conversion (safe)
        chunk["<BID>"] = pd.to_numeric(chunk["<BID>"], errors="coerce")
        chunk["<ASK>"] = pd.to_numeric(chunk["<ASK>"], errors="coerce")
        chunk = chunk.dropna(subset=["<BID>", "<ASK>"])

        # cut to END_AT
        chunk = chunk[chunk["dt"] <= END_AT]
        if chunk.empty:
            continue

                # Vectorized M5 build (FAST)
        chunk = chunk.sort_values("dt")

        chunk["mid"] = (chunk["<BID>"] + chunk["<ASK>"]) / 2.0
        chunk["spread"] = chunk["<ASK>"] - chunk["<BID>"]

        chunk = chunk.set_index("dt")

        resampled = chunk.resample("5min", label="left", closed="left")

        m5 = resampled.agg({
            "<BID>": ["first", "max", "min", "last"],
            "<ASK>": ["first", "max", "min", "last"],
            "mid": ["first", "max", "min", "last"],
            "spread": ["mean", "min", "max"],
        })

        


        m5.columns = [
            "bid_open", "bid_high", "bid_low", "bid_close",
            "ask_open", "ask_high", "ask_low", "ask_close",
            "mid_open", "mid_high", "mid_low", "mid_close",
            "spread_mean", "spread_min", "spread_max",
        ]
        
        m5["tick_volume"] = resampled.size()
        
        m5 = m5.dropna(subset=["bid_open"])

        m5 = m5.reset_index()  # brings dt back as a column
        m5["timestamp"] = m5["dt"].dt.strftime("%Y-%m-%d %H:%M:%S+0000")
        m5 = m5.drop(columns=["dt"])

        m5 = m5[columns]

        m5.to_csv(OUT_PATH, mode="a", header=False, index=False)

        total_bars += len(m5)
        if total_bars and total_bars % 20000 == 0:
            print("Bars written:", total_bars, "| last:", m5["timestamp"].iloc[-1])



    print("DONE. Bars written:", total_bars)
    print("Output:", OUT_PATH)


if __name__ == "__main__":
    main()
