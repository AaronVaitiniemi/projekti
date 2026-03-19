from __future__ import annotations

from pathlib import Path
import pandas as pd


PAIR = "EURUSD"
MONTH_DIR = Path("data") / "m5"
OUT_FULL = Path("data") / f"{PAIR}_M5_full.csv"
OUT_DEV  = Path("data") / f"{PAIR}_M5_dev.csv"

DEV_DAYS = 92


def main():
    files = sorted(MONTH_DIR.glob(f"{PAIR}_M5_????-??.csv"))
    if not files:
        raise SystemExit(f"No monthly files found in {MONTH_DIR}")

    print(f"Found {len(files)} monthly files")

    # Stream-concat (memory reasonable)
    first = True
    if OUT_FULL.exists():
        OUT_FULL.unlink()

    for f in files:
        df = pd.read_csv(f)
        df.to_csv(OUT_FULL, mode="a", index=False, header=first)
        first = False
        print(f"Appended {f.name} rows={len(df)}")

    df_all = pd.read_csv(OUT_FULL)
    ts = pd.to_datetime(df_all["timestamp"], utc=True)
    cutoff = ts.max() - pd.Timedelta(days=DEV_DAYS)
    df_dev = df_all.loc[ts >= cutoff].copy()
    df_dev.to_csv(OUT_DEV, index=False)

    print(f"\nWrote full: {OUT_FULL} rows={len(df_all)}")
    print(f"Wrote dev : {OUT_DEV} rows={len(df_dev)}")


if __name__ == "__main__":
    main()
