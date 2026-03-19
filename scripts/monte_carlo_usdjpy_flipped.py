import pandas as pd
import numpy as np

FILE = "out/trades_EURUSD_usdjpy.csv"
SIMS = 10000

df = pd.read_csv(FILE)
r = -df["result_r"].astype(float).values  # flipped

max_dds = []
for _ in range(SIMS):
    shuffled = np.random.permutation(r)
    equity = np.cumsum(shuffled)
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    max_dds.append(dd.max())

max_dds = np.array(max_dds)

print("Monte Carlo DD ({} sims)".format(SIMS))
print("Median Max DD:", np.median(max_dds))
print("95% Worst DD:", np.percentile(max_dds, 95))
print("Worst DD:", max_dds.max())
