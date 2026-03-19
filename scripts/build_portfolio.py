import pandas as pd
from pathlib import Path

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

# sort by entry time
portfolio = portfolio.sort_values("entry_time")

portfolio.to_csv(output_file, index=False)

print(f"Saved portfolio trades to {output_file}")
print(f"Total trades: {len(portfolio)}")
