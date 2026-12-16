import  pandas as pd

files = [
    r"C:\StockScanner\data\support_resistance\AAPL_5m_swing_points.csv",
    r"C:\StockScanner\data\support_resistance\zones\AAPL_5m_zones.csv"
]

for file in files:
    df = pd.read_csv(file)
    print("\nFile: ", file)
    print("COLUMNS: ", df.columns.tolist())
    print(df.head(3).to_string(index=False))