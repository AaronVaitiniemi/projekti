import pandas as pd
from pathlib import Path

TICKS_PATH = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data/GBPUSD_202602020001_202602202358.csv")
OUT_PATH   = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\GBPUSD_M5_dev.csv")


END_AT = pd.Timestamp("2026-12-31 23:59:59+00:00")
CHUNKSIZE = 2_000_000


def parse_dt(date_s: pd.Series, time_s: pd.Series) -> pd.Series:
    s = date_s.astype(str) + " " + time_s.astype(str)

    # parse as naive
    dt = pd.to_datetime(s, format="%Y.%m.%d %H:%M:%S.%f", errors="coerce")
    m = dt.isna()
    if m.any():
        dt2 = pd.to_datetime(s[m], format="%Y.%m.%d %H:%M:%S", errors="coerce")
        dt.loc[m] = dt2

    # localize to MT5 server timezone (handles DST)
    dt = dt.dt.tz_localize("Europe/Helsinki")

    return dt


def finalize_bar(bar_time: pd.Timestamp,
                 bid_prices: list[float],
                 ask_prices: list[float],
                 count: int) -> dict:
    bid_o = bid_prices[0]
    bid_h = max(bid_prices)
    bid_l = min(bid_prices)
    bid_c = bid_prices[-1]

    ask_o = ask_prices[0]
    ask_h = max(ask_prices)
    ask_l = min(ask_prices)
    ask_c = ask_prices[-1]

    mid_prices = [(b + a) / 2.0 for b, a in zip(bid_prices, ask_prices)]
    mid_o = mid_prices[0]
    mid_h = max(mid_prices)
    mid_l = min(mid_prices)
    mid_c = mid_prices[-1]

    spreads = [a - b for b, a in zip(bid_prices, ask_prices)]
    spr_mean = sum(spreads) / len(spreads)
    spr_min = min(spreads)
    spr_max = max(spreads)

    ts = bar_time.strftime("%Y-%m-%d %H:%M:%S+0000")
    return {
        "timestamp": ts,
        "bid_open": bid_o, "bid_high": bid_h, "bid_low": bid_l, "bid_close": bid_c,
        "ask_open": ask_o, "ask_high": ask_h, "ask_low": ask_l, "ask_close": ask_c,
        "mid_open": mid_o, "mid_high": mid_h, "mid_low": mid_l, "mid_close": mid_c,
        "spread_mean": spr_mean, "spread_min": spr_min, "spread_max": spr_max,
        "tick_volume": float(count),
    }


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

    cur_bar_time = None
    cur_bid: list[float] = []
    cur_ask: list[float] = []
    cur_count = 0
    total_bars = 0

    for chunk in pd.read_csv(
        TICKS_PATH,
        sep="\t",
        engine="python",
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

        # ensure order inside chunk
        chunk = chunk.sort_values("dt")

        for dt, bid, ask in zip(chunk["dt"].to_list(),
                               chunk["<BID>"].to_list(),
                               chunk["<ASK>"].to_list()):
            bar_time = dt.floor("5min")
            bar_time_utc = bar_time.tz_convert("UTC")

            if cur_bar_time is None:
                cur_bar_time = bar_time_utc

            if bar_time_utc != cur_bar_time:
                row = finalize_bar(cur_bar_time, cur_bid, cur_ask, cur_count)
                pd.DataFrame([row]).to_csv(OUT_PATH, mode="a", header=False, index=False)
                total_bars += 1

                cur_bar_time = bar_time_utc
                cur_bid = [float(bid)]
                cur_ask = [float(ask)]
                cur_count = 1
            else:
                cur_bid.append(float(bid))
                cur_ask.append(float(ask))
                cur_count += 1

        if total_bars and total_bars % 20000 == 0:
            print("Bars written:", total_bars, "| last:", cur_bar_time)

    if cur_bar_time is not None and cur_bid:
        row = finalize_bar(cur_bar_time, cur_bid, cur_ask, cur_count)
        pd.DataFrame([row]).to_csv(OUT_PATH, mode="a", header=False, index=False)
        total_bars += 1

    print("DONE. Bars written:", total_bars)
    print("Output:", OUT_PATH)


if __name__ == "__main__":
    main()
