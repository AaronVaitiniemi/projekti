import pandas as pd

path = r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv"
output = r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_H1_full.csv"

cols = ["date", "time", "bid", "ask", "last", "volume", "flags"]

TF = "1h"            # <- lowercase for your pandas
CHUNK = 5_000_000    # <- start here

carryover = pd.DataFrame()
all_hours = []
rows = 0

for chunk in pd.read_csv(
    path,
    sep="\t",
    engine="python",
    names=cols,
    chunksize=CHUNK
):
    rows += len(chunk)
    print(f"Read rows: {rows:,}", end="\r")

    chunk["timestamp"] = pd.to_datetime(
        chunk["date"].astype(str) + " " + chunk["time"].astype(str),
        format="%Y.%m.%d %H:%M:%S.%f",
        errors="coerce"
    )

    chunk = chunk.dropna(subset=["timestamp", "bid", "ask"])

    chunk["bid"] = pd.to_numeric(chunk["bid"], errors="coerce")
    chunk["ask"] = pd.to_numeric(chunk["ask"], errors="coerce")
    chunk = chunk.dropna(subset=["bid", "ask"])

    chunk = chunk.set_index("timestamp").sort_index()

    chunk["mid"] = (chunk["bid"] + chunk["ask"]) / 2
    chunk["spread"] = chunk["ask"] - chunk["bid"]

    if not carryover.empty:
        chunk = pd.concat([carryover, chunk]).sort_index()

    last_ts = chunk.index.max()
    cutoff = last_ts.floor(TF)

    full_data = chunk[chunk.index < cutoff]
    carryover = chunk[chunk.index >= cutoff]

    h1 = full_data["mid"].resample(TF).ohlc()
    h1["spread_mean"] = full_data["spread"].resample(TF).mean()
    h1["spread_max"] = full_data["spread"].resample(TF).max()
    h1["tick_count"] = full_data["mid"].resample(TF).count()

    h1 = h1.dropna()
    all_hours.append(h1)

print("\nFinishing last partial chunk...")

if not carryover.empty:
    h1_final = carryover["mid"].resample(TF).ohlc()
    h1_final["spread_mean"] = carryover["spread"].resample(TF).mean()
    h1_final["spread_max"] = carryover["spread"].resample(TF).max()
    h1_final["tick_count"] = carryover["mid"].resample(TF).count()
    h1_final = h1_final.dropna()
    all_hours.append(h1_final)

result = pd.concat(all_hours).sort_index()
result.to_csv(output)

print("Saved:", output)
print(result.head())
print(result.tail())
