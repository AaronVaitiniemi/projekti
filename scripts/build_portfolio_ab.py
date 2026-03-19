import pandas as pd

a = pd.read_csv("out/trades_PORTFOLIO_A.csv")
a["strategy"] = "A"

b = pd.read_csv("out/trades_PORTFOLIO_B.csv")
b["strategy"] = "B"

portfolio = pd.concat([a, b], ignore_index=True).sort_values("entry_time")
portfolio.to_csv("out/trades_PORTFOLIO_AB_tagged.csv", index=False)

print("Saved out/trades_PORTFOLIO_AB_tagged.csv")
print("Total trades:", len(portfolio))
