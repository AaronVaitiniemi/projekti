import pandas as pd

df = pd.read_csv("data/EURUSD_M5_full.csv")
ts = pd.to_datetime(df["timestamp"], utc=True).sort_values()

diff = ts.diff().dropna()
print("Max gap:", diff.max())
print("Gaps > 5 minutes:", (diff > pd.Timedelta(minutes=5)).sum())
print("Example biggest gaps:")
print(diff.sort_values(ascending=False).head(10))
