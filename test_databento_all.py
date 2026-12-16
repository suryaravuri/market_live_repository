import os
from pathlib import Path

import databento as db
from dotenv import load_dotenv

from live_market.futures.futures_config import (
    DATASET,
    CONTINUOUS_SYMBOLS,
    SCHEMA,
    MAX_TEST_COST,
)

load_dotenv(override=True)

api_key = os.getenv("DATABENTO_API_KEY")

if not api_key:
    raise RuntimeError("Databento API key missing")

client = db.Historical(key=api_key)

params = {
    "dataset": DATASET,
    "symbols": CONTINUOUS_SYMBOLS,
    "stype_in": "continuous",
    "schema": SCHEMA,
    "start": "2026-12-04T14:30:00Z",
    "end": "2026-12-04T15:30:00Z",
}

cost = client.metadata.get_cost(**params)

print(f"Estimated cost: ${cost:.6f}")

if cost > MAX_TEST_COST:
    raise RuntimeError("Estimated cost exceeds limit")

data = client.timeseries.get_range(**params)

df = data.to_df()

print("\nTotal candles:", len(df))

print("\nFutures summary:")

if df.empty:
    raise RuntimeError("No candles returned")

summary = df.groupby("symbol").agg(
    candles=("close", "count"),
    open=("open", "first"),
    high=("high", "max"),
    low=("low", "min"),
    close=("close", "last"),
    volume=("volume", "sum"),
)

print(summary.to_string())

received = set(df["symbol"].unique())
expected = set(CONTINUOUS_SYMBOLS)

print("\nRequested symbols:", len(expected))
print("Received symbols:", len(received))
print("Missing symbols:", sorted(expected - received))

output = Path("data/live/futures/test")
output.mkdir(parents=True, exist_ok=True)

df.to_csv(output / "all_futures_test.csv")

summary.to_csv(output / "futures_summary.csv")

print("\nFiles saved successfully")