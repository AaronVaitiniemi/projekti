import pandas as pd

path = r"data/USDJPY_M5_full.csv"

ts = pd.read_csv(path, usecols=["timestamp"])["timestamp"]
ts = pd.to_datetime(ts, utc=True)
ts = ts.sort_values().reset_index(drop=True)

diff = ts.diff()
big = diff[diff > pd.Timedelta(minutes=5)]

print("Rows:", len(ts))
print("Big gaps (>5min):", len(big))
print("\nTop 10 biggest gaps:")
print(big.sort_values(ascending=False).head(10))

if not big.empty:
    biggest_pos = big.sort_values(ascending=False).index[0]
    prev_ts = ts.iloc[biggest_pos - 1]
    next_ts = ts.iloc[biggest_pos]
    print("\nBiggest gap from:", prev_ts, "to:", next_ts, "gap:", next_ts - prev_ts)
