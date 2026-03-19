import pandas as pd

INP = "out/trades_PORTFOLIO_V13_MULTI.csv"
OUT = "out/trades_PORTFOLIO_V13_WEIGHTED_OPTION_B_PLUS.csv"
BASE_RISK = 0.005  # simulator base (0.5%)

risk = {
    "USDCAD": 0.0065,
    "GBPUSD": 0.0048,
    "EURUSD": 0.0043,
    "USDJPY": 0.0043,
    "EURJPY": 0.0038,
}

df = pd.read_csv(INP)
df = df[df["symbol"].isin(risk.keys())].copy()

df["risk_target"] = df["symbol"].map(risk)
df["multiplier"] = df["risk_target"] / BASE_RISK
df["result_r"] = df["result_r"].astype(float) * df["multiplier"].astype(float)

df.to_csv(OUT, index=False)

print("Saved:", OUT)
print("Trades:", len(df))
print("Symbols:", df["symbol"].value_counts().to_dict())
print("Total weighted R:", float(df["result_r"].sum()))
print("Avg weighted R:", float(df["result_r"].mean()))
