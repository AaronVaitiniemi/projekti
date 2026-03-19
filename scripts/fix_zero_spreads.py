import pandas as pd

path = r"data/GBPUSD_M5_full.csv"
out_path = r"data/GBPUSD_M5_full_clean.csv"

df = pd.read_csv(path, parse_dates=["timestamp"])

# Only compute median from non-zero spreads
median_spread = df.loc[df["spread_mean"] > 0, "spread_mean"].median()

mask = df["spread_mean"] == 0

print("Zero-spread bars:", mask.sum())
print("Replacing with median spread:", median_spread)

df.loc[mask, "spread_mean"] = median_spread
df.loc[mask, "spread_min"] = median_spread
df.loc[mask, "spread_max"] = median_spread

df.to_csv(out_path, index=False)

print("Saved cleaned file to:", out_path)
