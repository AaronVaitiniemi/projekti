import pandas as pd
import numpy as np

FILE = "out/trades_EURUSD_usdjpy.csv"

df = pd.read_csv(FILE)
r = -df["result_r"].astype(float).values  # flipped

print("Total trades:", len(r))
print("Total R:", r.sum())
print("Avg R:", r.mean())
print("Best trade:", r.max())
print("Worst trade:", r.min())

r_minus_1 = np.delete(r, r.argmax())
print("\nAfter removing best trade:")
print("Total R:", r_minus_1.sum())
print("Avg R:", r_minus_1.mean())

best_two_idx = np.argsort(r)[-2:]
r_minus_2 = np.delete(r, best_two_idx)
print("\nAfter removing best 2 trades:")
print("Total R:", r_minus_2.sum())
print("Avg R:", r_minus_2.mean())

df["year"] = pd.to_datetime(df["date"]).dt.year
tmp = df.copy()
tmp["r_flipped"] = -tmp["result_r"].astype(float)
yearly = tmp.groupby("year")["r_flipped"].sum()

print("\nFlipped R by year:")
print(yearly.sort_index())
print("\nTop contributing years:")
print(yearly.sort_values(ascending=False).head(5))
