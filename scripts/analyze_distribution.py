import pandas as pd
import numpy as np

FILE = "out/trades_EURUSD_full.csv"

df = pd.read_csv(FILE)

r = df["result_r"].values

print("Total trades:", len(r))
print("Total R:", r.sum())
print("Avg R:", r.mean())
print("Best trade:", r.max())
print("Worst trade:", r.min())

# Remove best trade
r_minus_1 = np.delete(r, r.argmax())
print("\nAfter removing best trade:")
print("Total R:", r_minus_1.sum())
print("Avg R:", r_minus_1.mean())

# Remove best two trades
best_two_idx = np.argsort(r)[-2:]
r_minus_2 = np.delete(r, best_two_idx)
print("\nAfter removing best 2 trades:")
print("Total R:", r_minus_2.sum())
print("Avg R:", r_minus_2.mean())

# Year contribution
df["year"] = pd.to_datetime(df["date"]).dt.year
yearly = df.groupby("year")["result_r"].sum()

print("\nR by year:")
print(yearly)

print("\nLargest contributing year:")
print(yearly.sort_values(ascending=False).head(3))
