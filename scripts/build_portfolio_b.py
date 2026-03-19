import pandas as pd

files = [
    "out/trades_GBPUSD_full_v8_tpr1p8_spr1p5_minsl8p0_maxsl35p0_kasiaatr0p55.csv",
    "out/trades_USDJPY_full_v8_tpr1p8_spr1p5_minsl8p0_maxsl35p0_kasiaatr0p55.csv",
    "out/trades_EURJPY_full_v8_tpr1p8_spr2p0_minsl8p0_maxsl35p0_kasiaatr0p55.csv",
    "out/trades_AUDUSD_full_v8_tpr1p8_spr1p5_minsl8p0_maxsl35p0_kasiaatr0p55.csv",
]

output_file = "out/trades_PORTFOLIO_B.csv"

dfs = [pd.read_csv(f) for f in files]
portfolio = pd.concat(dfs, ignore_index=True)

portfolio = portfolio.sort_values("entry_time")
portfolio.to_csv(output_file, index=False)

print(f"Saved portfolio trades to {output_file}")
print(f"Total trades: {len(portfolio)}")
