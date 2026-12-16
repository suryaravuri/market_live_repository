import os
from pathlib import Path

import databento as db
from dotenv import load_dotenv

load_dotenv(override=True)

api_key = os.getenv("DATABENTO_API_KEY")

if not api_key:
    raise RuntimeError("Databento API key missing")

client = db.Historical(key=api_key)

symbols = [
    "GC.c.0", "GC.v.0", "GC.n.0",
    "MGC.c.0", "MGC.v.0", "MGC.n.0",
    "SI.c.0", "SI.v.0", "SI.n.0",
    "SIL.c.0", "SIL.v.0", "SIL.n.0",
]

params = {
    "dataset": "GLBX.MDP3",
    "symbols": symbols,
    "stype_in": "continuous",
    "schema": "ohlcv-1m",
    "start": "2026-12-04T14:30:00Z",
    "end": "2026-12-04T15:30:00Z",
}

cost = client.metadata.get_cost(**params)

print(f"Estimated cost: ${cost:.6f}")

if cost > 0.10:
    raise RuntimeError("Estimated cost exceeds limit")

data = client.timeseries.get_range(**params)

df = data.to_df()

if df.empty:
    raise RuntimeError("No data returned")

summary = df.groupby("symbol").agg(
    candles=("close", "count"),
    instrument_id=("instrument_id", "last"),
    open=("open", "first"),
    high=("high", "max"),
    low=("low", "min"),
    close=("close", "last"),
    volume=("volume", "sum"),
)

print("\nContract selection comparison:")
print(summary.to_string())

received = set(df["symbol"].unique())

print("\nMissing symbols:")
print(sorted(set(symbols) - received))

output = Path("data/live/futures/test")
output.mkdir(parents=True, exist_ok=True)

df.to_csv(output / "rollover_test.csv")

summary.to_csv(
    output / "rollover_summary.csv"
)

print("\nRollover test completed")