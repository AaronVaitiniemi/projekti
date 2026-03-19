import pandas as pd

path = r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv"

# first row
first = pd.read_csv(path, sep="\t", engine="python", usecols=["<DATE>", "<TIME>"], nrows=1)
first_ts = first["<DATE>"].iloc[0] + " " + first["<TIME>"].iloc[0]

# last row (read last ~500KB)
with open(path, "rb") as f:
    f.seek(0, 2)
    size = f.tell()
    f.seek(max(size - 500_000, 0))
    tail = f.read().decode("utf-8", errors="ignore").splitlines()

last_line = next(line for line in reversed(tail) if line.strip() and not line.startswith("<DATE>"))
parts = last_line.split("\t")
last_ts = parts[0] + " " + parts[1]

print("First timestamp:", first_ts)
print("Last timestamp:", last_ts)
