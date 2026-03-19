import pandas as pd

PATH = "data/EURUSD_M5_full_mt5_20160210_20251231.csv"

ts = pd.to_datetime(pd.read_csv(PATH, usecols=["timestamp"])["timestamp"], utc=True).sort_values()
diff = ts.diff().dropna()

print("Start:", ts.min())
print("End:  ", ts.max())
print("Rows: ", len(ts))
print("Max gap:", diff.max())
print("Gaps > 5 minutes:", (diff > pd.Timedelta(minutes=5)).sum())
print("Top gaps:")
print(diff.sort_values(ascending=False).head(10))
