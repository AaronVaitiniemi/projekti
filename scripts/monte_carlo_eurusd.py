import pandas as pd
import numpy as np

FILE = "out/trades_EURUSD_full.csv"
SIMS = 10000

df = pd.read_csv(FILE)
r = df["result_r"].values

n = len(r)

final_R = []
max_dds = []

for _ in range(SIMS):
    shuffled = np.random.permutation(r)

    equity = np.cumsum(shuffled)
    peak = np.maximum.accumulate(equity)
    drawdown = peak - equity
    max_dd = drawdown.max()

    final_R.append(equity[-1])
    max_dds.append(max_dd)

final_R = np.array(final_R)
max_dds = np.array(max_dds)

print("Monte Carlo Results ({} sims)".format(SIMS))
print("Median Final R:", np.median(final_R))
print("5% Worst Final R:", np.percentile(final_R, 5))
print("Worst Final R:", final_R.min())

print("\nDrawdown Stats:")
print("Median Max DD:", np.median(max_dds))
print("95% Worst DD:", np.percentile(max_dds, 95))
print("Worst DD:", max_dds.max())
