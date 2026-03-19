import pandas as pd

path = r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv"

cols = ["date", "time", "bid", "ask", "last", "volume", "flags"]

min_ts = None
max_ts = None
rows = 0

for chunk in pd.read_csv(
    path,
    sep="\t",
    engine="python",
    names=cols,
    chunksize=2_000_000,   # adjust smaller if needed (e.g. 500_000)
):
    # build timestamps for this chunk only
    ts = pd.to_datetime(
        chunk["date"].astype(str) + " " + chunk["time"].astype(str),
        format="%Y.%m.%d %H:%M:%S.%f",
        errors="coerce",
    ).dropna()

    if not ts.empty:
        cmin = ts.min()
        cmax = ts.max()
        min_ts = cmin if min_ts is None else min(min_ts, cmin)
        max_ts = cmax if max_ts is None else max(max_ts, cmax)

    rows += len(chunk)
    print(f"Scanned rows: {rows:,} | current min={min_ts} max={max_ts}", end="\r")

print("\nDone.")
print("First timestamp:", min_ts)
print("Last timestamp:", max_ts)
