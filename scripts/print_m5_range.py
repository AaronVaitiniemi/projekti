import pandas as pd

df = pd.read_csv("data/USDCAD_M5_full.csv", usecols=["timestamp"])
ts = pd.to_datetime(df["timestamp"], utc=True)

print("Start:", ts.min())
print("End:  ", ts.max())
print("Rows: ", len(df))
