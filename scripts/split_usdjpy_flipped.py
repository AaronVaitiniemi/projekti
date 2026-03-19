import pandas as pd
import numpy as np

FILE = "out/trades_EURUSD_usdjpy.csv"  # yes, misnamed in output
SPLIT_DATE = "2021-01-01"

def stats(df: pd.DataFrame, label: str) -> None:
    if df.empty:
        print(f"\n{label}: NO TRADES")
        return

    df = df.copy()
    df["result_r"] = -df["result_r"].astype(float)  # flip here

    # sort by exit_time for equity curve
    df["exit_time"] = pd.to_datetime(df["exit_time"], utc=True, errors="coerce")
    df = df.sort_values("exit_time")

    r = df["result_r"].values
    n = len(r)

    winrate = (r > 0).mean() * 100.0
    avg_r = r.mean()
    total_r = r.sum()

    gp = r[r > 0].sum()
    gl = -r[r < 0].sum()
    pf = (gp / gl) if gl > 0 else float("inf")

    equity = np.cumsum(r)
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    max_dd = dd.max() if n else 0.0

    print(f"\n{label}")
    print(f"Date range: {df['date'].min()} -> {df['date'].max()}")
    print(f"Total trades: {n}")
    print(f"Winrate: {winrate:.2f}%")
    print(f"Avg R: {avg_r:.4f}")
    print(f"Total R: {total_r:.4f}")
    print(f"Profit factor: {pf:.2f}")
    print(f"Max drawdown (R): {max_dd:.4f}")

def main():
    df = pd.read_csv(FILE)
    df["date"] = pd.to_datetime(df["date"]).dt.date

    split = pd.to_datetime(SPLIT_DATE).date()
    first = df[df["date"] < split]
    second = df[df["date"] >= split]

    stats(first, f"FIRST HALF (< {split})")
    stats(second, f"SECOND HALF (>= {split})")

if __name__ == "__main__":
    main()
