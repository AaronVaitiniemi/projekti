import pandas as pd
import numpy as np

FILE = "out/trades_EURUSD_full.csv"
SPLIT_DATE = "2021-01-01"  # 2016–2020 vs 2021–2025

def compute_stats(df: pd.DataFrame, label: str) -> None:
    if df.empty:
        print(f"\n{label}: NO TRADES")
        return

    # Use exit_time for ordering if present, otherwise entry_time
    tcol = "exit_time" if "exit_time" in df.columns else "entry_time"
    df = df.copy()
    df[tcol] = pd.to_datetime(df[tcol], utc=True, errors="coerce")
    df = df.sort_values(tcol)

    r = df["result_r"].astype(float).values

    total_trades = len(r)
    wins = (r > 0).sum()
    losses = (r < 0).sum()
    winrate = wins / total_trades * 100.0

    avg_r = r.mean()
    total_r = r.sum()

    gross_profit = r[r > 0].sum()
    gross_loss = -r[r < 0].sum()  # positive number
    pf = (gross_profit / gross_loss) if gross_loss > 0 else float("inf")

    equity = np.cumsum(r)
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    max_dd = dd.max() if len(dd) else 0.0

    print(f"\n{label}")
    print(f"Date range: {df['date'].min()} -> {df['date'].max()}")
    print(f"Total trades: {total_trades}")
    print(f"Winrate: {winrate:.2f}%")
    print(f"Avg R: {avg_r:.4f}")
    print(f"Total R: {total_r:.4f}")
    print(f"Profit factor: {pf:.2f}")
    print(f"Max drawdown (R): {max_dd:.4f}")

    # Year table (like your backtest output)
    df["year"] = pd.to_datetime(df["date"]).dt.year
    rows = []
    for y, g in df.groupby("year"):
        rr = g["result_r"].astype(float).values
        gp = rr[rr > 0].sum()
        gl = -rr[rr < 0].sum()
        y_pf = (gp / gl) if gl > 0 else float("inf")
        eq = np.cumsum(rr)
        pk = np.maximum.accumulate(eq)
        y_dd = (pk - eq).max() if len(eq) else 0.0
        rows.append((y, len(rr), (rr > 0).mean() * 100.0, rr.mean(), y_pf, y_dd))

    print("\nYear | Trades | Winrate | Avg R | PF | MaxDD")
    for y, n, wr, ar, ypf, ydd in rows:
        pf_str = "inf" if np.isinf(ypf) else f"{ypf:.2f}"
        print(f"{y} | {n} | {wr:.2f}% | {ar:.4f} | {pf_str} | {ydd:.4f}")

def main():
    df = pd.read_csv(FILE)
    df["date"] = pd.to_datetime(df["date"]).dt.date

    split = pd.to_datetime(SPLIT_DATE).date()
    first = df[df["date"] < split]
    second = df[df["date"] >= split]

    compute_stats(first, f"FIRST HALF (< {split})")
    compute_stats(second, f"SECOND HALF (>= {split})")

if __name__ == "__main__":
    main()
