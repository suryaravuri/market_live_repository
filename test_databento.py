import os
import databento as db

from dotenv import load_dotenv

load_dotenv(override=True)

API_KEY = os.getenv("DATABENTO_API_KEY")
DATASET = "GLBX.MDP3"

if not API_KEY:
    raise RuntimeError("Databento API key missing")

client = db.Historical(key=API_KEY)

print("Testing Databento connectivity...")

# Test authentication and dataset availability
datasets = client.metadata.list_datasets()

print("API authentication: PASSED")
print("CME Globex available:", DATASET in datasets)

# Historical test window
params = {
    "dataset": DATASET,
    "symbols": ["ES.c.0", "NQ.c.0"],
    "stype_in": "continuous",
    "schema": "ohlcv-1m",
    "start": "2026-12-04T14:30:00Z",
    "end": "2026-12-04T14:40:00Z",
}

# Estimate cost before retrieving data
cost = client.metadata.get_cost(**params)

print(f"Estimated data cost: ${cost:.6f}")

if cost > 0.10:
    raise RuntimeError("Estimated cost exceeds test limit")

data = client.timeseries.get_range(**params)

df = data.to_df()

print("\nFutures historical data:")
print(df.to_string())

print("\nTotal candles:", len(df))

if "symbol" in df.columns:
    print("\nCandles by symbol:")
    print(df.groupby("symbol").size())

os.makedirs("data/live/futures/test", exist_ok=True)

output = "data/live/futures/test/futures_test.csv"

df.to_csv(output)

print("\nSaved:", output)
print("Databento historical test: COMPLETED")