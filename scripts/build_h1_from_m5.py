import pandas as pd
from pathlib import Path

<<<<<<< HEAD
m5_path = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\USDJPY_M5_full.csv")
out_h1  = m5_path.with_name("USDJPY_H1_full.csv")
out_h4  = m5_path.with_name("USDJPY_H4_full.csv")
=======
m5_path = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\USDCAD_M5_full.csv")
out_h1  = m5_path.with_name("USDCAD_H1_full.csv")
out_h4  = m5_path.with_name("USDCAD_H4_full.csv")
>>>>>>> 832159dca6bc07fe4b77c373b51f9e702d4822ce

df = pd.read_csv(m5_path, parse_dates=["timestamp"])
df = df.set_index("timestamp").sort_index()

# H1
h1 = df.resample("1h").agg({
    "bid_open": "first",
    "bid_high": "max",
    "bid_low":  "min",
    "bid_close":"last",

    "ask_open": "first",
    "ask_high": "max",
    "ask_low":  "min",
    "ask_close":"last",

    "mid_open": "first",
    "mid_high": "max",
    "mid_low":  "min",
    "mid_close":"last",

    "spread_mean": "mean",
    "spread_min":  "min",
    "spread_max":  "max",
    "tick_volume": "sum",
}).dropna()

h1.to_csv(out_h1)

# H4
h4 = df.resample("4h").agg({
    "bid_open": "first",
    "bid_high": "max",
    "bid_low":  "min",
    "bid_close":"last",

    "ask_open": "first",
    "ask_high": "max",
    "ask_low":  "min",
    "ask_close":"last",

    "mid_open": "first",
    "mid_high": "max",
    "mid_low":  "min",
    "mid_close":"last",

    "spread_mean": "mean",
    "spread_min":  "min",
    "spread_max":  "max",
    "tick_volume": "sum",
}).dropna()

h4.to_csv(out_h4)

print("Saved:", out_h1)
print("Saved:", out_h4)
print("H1 rows:", len(h1), "H4 rows:", len(h4))
