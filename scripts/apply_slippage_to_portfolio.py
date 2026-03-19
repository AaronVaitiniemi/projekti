import pandas as pd
from pathlib import Path

INP = "out/trades_PORTFOLIO_V13_WEIGHTED_OPTION_B.csv"

# Set this to 1 or 2 when you run it
SLIPPAGE_PIPS = 1.0

def pip_size(symbol: str) -> float:
    # JPY pairs typically pip = 0.01, most others pip = 0.0001
    return 0.01 if "JPY" in symbol else 0.0001

def find_col(df, candidates):
    for c in candidates:
        if c in df.columns:
            return c
    return None

df = pd.read_csv(INP)

sym_col = find_col(df, ["symbol", "Symbol"])
entry_col = find_col(df, ["entry", "entry_price", "entry_exec", "entry_fill", "open_price"])
sl_col = find_col(df, ["sl", "sl_price", "stop", "stop_price", "stop_loss"])

if sym_col is None or entry_col is None or sl_col is None:
    raise ValueError(
        f"Missing required columns. Need symbol+entry+sl. "
        f"Found: symbol={sym_col}, entry={entry_col}, sl={sl_col}. "
        f"Columns={list(df.columns)}"
    )

# Compute stop distance in pips
pip = df[sym_col].astype(str).map(pip_size)
stop_pips = (df[entry_col].astype(float) - df[sl_col].astype(float)).abs() / pip

# Avoid division by zero / nonsense
stop_pips = stop_pips.replace([0, float("inf")], pd.NA)
stop_pips = stop_pips.fillna(stop_pips.median())

# R penalty for round-trip slippage
r_penalty = (2.0 * SLIPPAGE_PIPS) / stop_pips

df["slip_pips"] = SLIPPAGE_PIPS
df["slip_r_penalty"] = r_penalty

# Apply penalty to result_r (slippage always hurts)
df["result_r"] = df["result_r"].astype(float) - df["slip_r_penalty"].astype(float)

out = Path(f"out/trades_PORTFOLIO_V13_WEIGHTED_OPTION_B_slip{SLIPPAGE_PIPS:g}p.csv")
df.to_csv(out, index=False)

print("Saved:", out)
print("Avg slip R penalty:", float(df["slip_r_penalty"].mean()))
print("Median slip R penalty:", float(df["slip_r_penalty"].median()))
print("Total R after slippage:", float(df["result_r"].sum()))
print("Avg R after slippage:", float(df["result_r"].mean()))
