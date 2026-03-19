import pandas as pd
from pathlib import Path

# === CONFIG ===
files = [
    "out/trades_EURUSD_full_v13_tpr1p0_spr1p0.csv",
    "out/trades_GBPUSD_full_v13_tpr1p0_spr1p0.csv",
    "out/trades_USDJPY_full_v13_tpr1p0_spr1p0.csv",
]

output_file = "out/trades_PORTFOLIO_V13.csv"

# === LOAD & MERGE ===
dfs = []
for f in files:
    df = pd.read_csv(f)
    df["symbol"] = Path(f).stem.split("_")[1]  # crude symbol extraction
    dfs.append(df)

portfolio = pd.concat(dfs, ignore_index=True)

# Sort chronologically
portfolio["entry_time"] = pd.to_datetime(portfolio["entry_time"])
portfolio = portfolio.sort_values("entry_time")

portfolio.to_csv(output_file, index=False)

print(f"Saved portfolio trades to {output_file}")
print(f"Total trades: {len(portfolio)}")
