import pandas as pd
from pathlib import Path

FILES = [
    "out/trades_EURUSD_full_v13_tpr1p8_spr1p0_run3.csv",
    "out/trades_GBPUSD_full_v13_tpr1p8_spr1p0.csv",
    "out/trades_USDJPY_full_v13_tpr1p8_spr1p0.csv",
    "out/trades_USDCAD_full_v13_tpr1p8_spr1p0.csv",
    "out/trades_EURJPY_full_v13_tpr1p8_spr3p0.csv",
    "out/trades_AUDUSD_full_v13_tpr1p8_spr3p0.csv",
]

OUT = "out/trades_PORTFOLIO_V13_MULTI.csv"

def infer_symbol(path: str) -> str:
    # expects filenames like trades_EURUSD_full_v13_...
    name = Path(path).name
    parts = name.split("_")
    return parts[1] if len(parts) > 2 else "UNKNOWN"

dfs = []
for f in FILES:
    p = Path(f)
    if not p.exists():
        raise FileNotFoundError(f"Missing file: {f}")

    df = pd.read_csv(p)

    # add symbol if not present
    if "symbol" not in df.columns:
        df["symbol"] = infer_symbol(f)

    # ensure timestamp column exists
    ts_col = None
    for c in ["timestamp", "entry_time", "time", "date_time"]:
        if c in df.columns:
            ts_col = c
            break
    if ts_col is None:
        raise ValueError(f"No timestamp-like column found in {f}. Columns={list(df.columns)}")

    # normalize to a single timestamp column (needed for sorting + daily rules)
    if ts_col != "timestamp":
        df["timestamp"] = df[ts_col]

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df = df.dropna(subset=["timestamp"])

    # require result_r (your simulator expects this)
    if "result_r" not in df.columns:
        raise ValueError(f"Missing result_r in {f}. Columns={list(df.columns)}")

    dfs.append(df)

port = pd.concat(dfs, ignore_index=True)
port = port.sort_values("timestamp").reset_index(drop=True)

Path(OUT).parent.mkdir(parents=True, exist_ok=True)
port.to_csv(OUT, index=False)

print(f"Saved portfolio: {OUT}")
print(f"Rows: {len(port)}")
print("Symbols:", port["symbol"].value_counts().to_dict())
print("Total R:", port["result_r"].sum())
print("Avg R:", port["result_r"].mean())
