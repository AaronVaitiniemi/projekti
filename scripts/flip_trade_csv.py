import sys
import pandas as pd
import numpy as np


def compute_stats(df: pd.DataFrame, label: str) -> None:
    if df.empty:
        print(f"\n{label}: NO TRADES")
        return

    # Order by exit_time if possible (more realistic equity curve ordering)
    tcol = "exit_time" if "exit_time" in df.columns else "entry_time"
    df = df.copy()
    df[tcol] = pd.to_datetime(df[tcol], utc=True, errors="coerce")
    df = df.sort_values(tcol)

    r = df["result_r"].astype(float).values

    total_trades = len(r)
    winrate = (r > 0).mean() * 100.0
    avg_r = r.mean()
    total_r = r.sum()

    gp = r[r > 0].sum()
    gl = -r[r < 0].sum()  # positive number
    pf = (gp / gl) if gl > 0 else float("inf")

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

    df["year"] = pd.to_datetime(df["date"]).dt.year
    rows = []
    for y, g in df.groupby("year"):
        rr = g["result_r"].astype(float).values
        y_gp = rr[rr > 0].sum()
        y_gl = -rr[rr < 0].sum()
        y_pf = (y_gp / y_gl) if y_gl > 0 else float("inf")
        eq = np.cumsum(rr)
        pk = np.maximum.accumulate(eq)
        y_dd = (pk - eq).max() if len(eq) else 0.0
        rows.append((y, len(rr), (rr > 0).mean() * 100.0, rr.mean(), y_pf, y_dd))

    print("\nYear | Trades | Winrate | Avg R | PF | MaxDD")
    for y, n, wr, ar, ypf, ydd in rows:
        pf_str = "inf" if np.isinf(ypf) else f"{ypf:.2f}"
        print(f"{y} | {n} | {wr:.2f}% | {ar:.4f} | {pf_str} | {ydd:.4f}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/flip_trade_csv.py out/trades_SYMBOL_full.csv")
        sys.exit(1)

    path = sys.argv[1]
    df = pd.read_csv(path)

    if "result_r" not in df.columns:
        raise SystemExit("ERROR: CSV missing 'result_r' column")

    compute_stats(df, f"ORIGINAL ({path})")

    flipped = df.copy()
    flipped["result_r"] = -flipped["result_r"].astype(float)
    compute_stats(flipped, f"FLIPPED ({path})  [result_r *= -1]")


if __name__ == "__main__":
    main()
