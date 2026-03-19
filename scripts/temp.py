import pandas as pd

df = pd.read_csv("data/GBPUSD_M5_full_clean.csv")
print("zero spread fraction:", (df["spread_mean"] == 0).mean())
