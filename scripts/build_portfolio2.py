import pandas as pd

# === CONFIG ===
files = [
    "out/trades_EURUSD_full_v7_tpr1p0_spr1p0_pdr120p0_minsl8p0_maxsl25p0_kasia0p6_katr0p8_dll3p0_tpmR.csv",
    "out/trades_EURGBP_full_v7_tpr1p0_spr1p2_pdr120p0_minsl8p0_maxsl25p0_kasia0p6_katr0p8_dll3p0_tpmR.csv",
    "out/trades_EURCHF_full_v7_tpr1p0_spr1p5_pdr120p0_minsl8p0_maxsl25p0_kasia0p6_katr0p8_dll3p0_tpmR.csv",
]
output_file = "out/trades_PORTFOLIO_A.csv"

# === LOAD + MERGE ===
dfs = []
for f in files:
    df = pd.read_csv(f)
    dfs.append(df)

portfolio = pd.concat(dfs, ignore_index=True)

# sort by entry time (important!)
portfolio = portfolio.sort_values("entry_time").reset_index(drop=True)

portfolio.to_csv(output_file, index=False)

print(f"Saved portfolio trades to {output_file}")
print(f"Total trades: {len(portfolio)}")

# === METRICS ===
# Find the right R column (your files usually have result_r)
r_col = None
for c in ["result_r", "R", "r", "result_R"]:
    if c in portfolio.columns:
        r_col = c
        break
if r_col is None:
    raise SystemExit(f"Couldn't find R column. Columns are: {list(portfolio.columns)}")

portfolio["R"] = pd.to_numeric(portfolio[r_col], errors="coerce").fillna(0.0)

# 1) Max drawdown in R (no compounding; pure R curve)
portfolio["cum_R"] = portfolio["R"].cumsum()
portfolio["peak_R"] = portfolio["cum_R"].cummax()
portfolio["dd_R"] = portfolio["cum_R"] - portfolio["peak_R"]
max_dd_R = portfolio["dd_R"].min()  # negative number
total_R = portfolio["R"].sum()
avg_R = portfolio["R"].mean()

print("\n=== Portfolio R Stats ===")
print(f"Total R: {total_R:.2f}R")
print(f"Avg R/trade: {avg_R:.4f}R")
print(f"Max drawdown: {max_dd_R:.2f}R")

# 2) Equity curve (compounded) for a few risk levels
def equity_curve(risk_pct: float, start_balance: float = 10_000.0):
    eq = start_balance
    peak = start_balance
    max_dd_pct = 0.0
    for r in portfolio["R"].values:
        eq *= (1.0 + (risk_pct / 100.0) * r)
        if eq > peak:
            peak = eq
        dd_pct = (eq - peak) / peak * 100.0
        if dd_pct < max_dd_pct:
            max_dd_pct = dd_pct
    return eq, max_dd_pct

print("\n=== Compounded Equity (start $10,000) ===")
for risk in [0.5, 1.0, 1.5, 2.0]:
    final_eq, max_dd_pct = equity_curve(risk)
    print(f"Risk {risk:.1f}% | Final: ${final_eq:,.0f} | MaxDD: {max_dd_pct:.1f}%")
