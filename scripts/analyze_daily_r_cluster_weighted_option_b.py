import pandas as pd

CSV = "out/trades_PORTFOLIO_V13_WEIGHTED_OPTION_B.csv"
BASE_RISK = 0.005  # 0.5%

df = pd.read_csv(CSV)
df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
df = df.dropna(subset=["timestamp"])

df["date"] = df["timestamp"].dt.date
daily_r = df.groupby("date")["result_r"].sum()

worst_r = daily_r.min()
best_r = daily_r.max()

print("Worst single-day weighted R:", round(worst_r, 4))
print("Best single-day weighted R:", round(best_r, 4))
print("Worst single-day % (base 0.5%):", round(worst_r * BASE_RISK * 100, 3), "%")
print("\nTop 5 worst days:")
print(daily_r.sort_values().head())
