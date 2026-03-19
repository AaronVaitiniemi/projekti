from pathlib import Path

path = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv")

TARGET_DATE = "2017.06.08"  # right before the big gap

seen = 0
with path.open("r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        if not line.strip():
            continue
        if line.startswith("<DATE>"):
            continue

        if line.startswith(TARGET_DATE):
            print("=== FIRST MATCH ===")
            print(repr(line[:500]))
            seen = 1
            break

    # print the next 30 lines after the match
    for i in range(30):
        line = next(f, "")
        if not line:
            break
        print(f"=== NEXT {i+1} ===")
        print(repr(line[:500]))

print("\nSeen match:", bool(seen))
