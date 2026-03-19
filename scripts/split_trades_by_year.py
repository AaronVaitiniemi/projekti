import pandas as pd
from pathlib import Path

src = Path("out/trades_EURUSD_full_v13_tpr1p0_spr1p0.csv")  # change file if needed

df = pd.read_csv(src)
df["entry_time"] = pd.to_datetime(df["entry_time"], utc=True)

df_a = df[df["entry_time"].dt.year <= 2020].copy()
df_b = df[df["entry_time"].dt.year >= 2021].copy()

out_a = src.with_name(src.stem + "_2016_2020.csv")
out_b = src.with_name(src.stem + "_2021_2025.csv")

df_a.to_csv(out_a, index=False)
df_b.to_csv(out_b, index=False)

print("Saved:", out_a, "rows", len(df_a))
print("Saved:", out_b, "rows", len(df_b))

