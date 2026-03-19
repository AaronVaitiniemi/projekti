import pandas as pd
from pathlib import Path

files = [
    "out/trades_EURUSD_full_v13_tpr1p0_spr2p0.csv",
    "out/trades_GBPUSD_full_v13_tpr1p0_spr2p0.csv",
    "out/trades_USDJPY_full_v13_tpr1p0_spr2p0.csv",
]

out_path = Path("out/trades_PORTFOLIO_V13_CONSERVATIVE.csv")

dfs = []
for f in files:
    p = Path(f)
    if not p.exists():
        raise FileNotFoundError(f"Missing: {p}")
    df = pd.read_csv(p)
    df["symbol"] = p.stem.split("_")[1]
    df["entry_time"] = pd.to_datetime(df["entry_time"], utc=True)
    dfs.append(df)

port = pd.concat(dfs, ignore_index=True).sort_values("entry_time")
port.to_csv(out_path, index=False)

print(f"Saved {out_path} rows={len(port)}")
