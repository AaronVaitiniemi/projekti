import pandas as pd

path = r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv"

df = pd.read_csv(path, sep="\t", engine="python")

print("Random rows:")
print(df.sample(5))

