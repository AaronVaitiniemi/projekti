import pandas as pd
from math import isfinite

def summarize(df: pd.DataFrame, name: str) -> pd.DataFrame:
    df = df.copy()
    df["result_r"] = pd.to_numeric(df["result_r"], errors="coerce").fillna(0.0)
    df["exit_time"] = pd.to_datetime(df["exit_time"], errors="coerce", utc=True)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    df = df.sort_values("exit_time", kind="mergesort")

    r = df["result_r"]
    total = len(df)
    wins = int((r > 0).sum())
    winrate = (wins / total * 100.0) if total else 0.0
    avg_r = float(r.mean()) if total else 0.0

    gross_profit = float(r[r > 0].sum())
    gross_loss = float(-r[r < 0].sum())
    if gross_loss > 0:
        pf = gross_profit / gross_loss
    else:
        pf = float("inf") if gross_profit > 0 else 0.0

    equity = r.cumsum()
    peak = equity.cummax()
    dd = peak - equity
    maxdd = float(dd.max()) if total else 0.0

    print(f"\n=== {name} ===")
    print(f"Total trades: {total}")
    print(f"Winrate: {winrate:.2f}%")
    print(f"Avg R: {avg_r:.4f}")
    print("Profit factor: inf" if not isfinite(pf) else f"Profit factor: {pf:.2f}")
    print(f"Max drawdown (R): {maxdd:.4f}")

    return df

def pf_of(s: pd.Series) -> float:
    gp = float(s[s > 0].sum())
    gl = float(-s[s < 0].sum())
    if gl > 0:
        return gp / gl
    return float("inf") if gp > 0 else 0.0

def main() -> None:
    eur = pd.read_csv("out/trades_full.csv")
    gbp = pd.read_csv("out/trades_gbp.csv")

    eur["symbol"] = "EURUSD"
    gbp["symbol"] = "GBPUSD"

    eur = summarize(eur, "EURUSD (out/trades_full.csv)")
    gbp = summarize(gbp, "GBPUSD (out/trades_gbp.csv)")

    combo = pd.concat([eur, gbp], ignore_index=True)
    combo = summarize(combo, "COMBINED PORTFOLIO (EURUSD+GBPUSD)")

    combo["year"] = combo["exit_time"].dt.year
    year = (
        combo.groupby("year")["result_r"]
        .agg(
            trades="size",
            winrate=lambda s: (s > 0).mean() * 100.0,
            avg_r="mean",
            pf=pf_of,
        )
        .reset_index()
        .sort_values("year")
    )

    print("\nYear | Trades | Winrate | Avg R | PF")
    for _, row in year.iterrows():
        pf = float(row["pf"])
        pf_str = "inf" if not isfinite(pf) else f"{pf:.2f}"
        print(
            f"{int(row['year'])} | {int(row['trades'])} | {row['winrate']:.2f}% | {row['avg_r']:.4f} | {pf_str}"
        )

if __name__ == "__main__":
    main()
