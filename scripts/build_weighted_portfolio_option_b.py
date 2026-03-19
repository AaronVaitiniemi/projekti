import pandas as pd

INP = "out/trades_PORTFOLIO_V13_MULTI.csv"
OUT = "out/trades_PORTFOLIO_V13_WEIGHTED_OPTION_B.csv"

BASE_RISK = 0.005  # 0.5%

# absolute risk-per-trade targets
risk = {
    "USDCAD": 0.0060,
    "GBPUSD": 0.0050,
    "EURUSD": 0.0045,
    "USDJPY": 0.0045,
    "EURJPY": 0.0040,
    # AUDUSD excluded
}

df = pd.read_csv(INP)

if "symbol" not in df.columns:
    raise ValueError("CSV missing 'symbol' column")

if "result_r" not in df.columns:
    raise ValueError("CSV missing 'result_r' column")

# Filter to Option B symbols only
df = df[df["symbol"].isin(risk.keys())].copy()

# Apply multiplier so result_r becomes "weighted R" relative to BASE_RISK
df["risk_target"] = df["symbol"].map(risk)
df["multiplier"] = df["risk_target"] / BASE_RISK
df["result_r"] = df["result_r"] * df["multiplier"]

df.to_csv(OUT, index=False)

print(f"Saved: {OUT}")
print("Trades:", len(df))
print("Symbols:", df["symbol"].value_counts().to_dict())
print("Total weighted R:", df["result_r"].sum())
print("Avg weighted R:", df["result_r"].mean())
