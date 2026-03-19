import pandas as pd

CSV = "out/trades_PORTFOLIO_V13_MULTI.csv"

df = pd.read_csv(CSV)

# Ensure timestamp column exists
df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)

# Create UTC date (this matches your simulator)
df["date"] = df["timestamp"].dt.date

# Sum R per day
daily_r = df.groupby("date")["result_r"].sum()

worst_day = daily_r.min()
best_day = daily_r.max()

print("Worst single-day R:", round(worst_day, 4))
print("Best single-day R:", round(best_day, 4))
print("Top 5 worst days:")
print(daily_r.sort_values().head())
