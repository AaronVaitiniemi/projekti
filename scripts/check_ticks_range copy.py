import csv
from pathlib import Path

import pandas as pd

path = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data/XAUUSD_201901020600_202512312358.csv")


# --- detect delimiter (tab vs comma) from first non-empty line ---
with path.open("r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        if line.strip():
            sample = line
            break

delim = "\t" if sample.count("\t") > sample.count(",") else ","

# --- read first row timestamp ---
first = pd.read_csv(
    path,
    sep=delim,
    engine="python",
    usecols=["<DATE>", "<TIME>"],
    nrows=1,
)
first_ts = f"{first['<DATE>'].iloc[0]} {first['<TIME>'].iloc[0]}"

# --- read last row timestamp (scan last chunk of file) ---
read_bytes = 5_000_000  # 5MB tail scan (safer for huge files)
with path.open("rb") as f:
    f.seek(0, 2)
    size = f.tell()
    f.seek(max(size - read_bytes, 0))
    tail_text = f.read().decode("utf-8", errors="ignore")

lines = [ln for ln in tail_text.splitlines() if ln.strip()]

# find last data line (not header)
last_line = None
for ln in reversed(lines):
    if not ln.startswith("<DATE>"):
        last_line = ln
        break

if last_line is None:
    raise RuntimeError("Could not find a data line in the file tail.")

parts = last_line.split(delim)
last_ts = f"{parts[0]} {parts[1]}"

print("Delimiter:", repr(delim))
print("First timestamp:", first_ts)
print("Last timestamp:", last_ts)
