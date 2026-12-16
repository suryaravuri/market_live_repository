import os
from pathlib import Path

import databento as db
from dotenv import load_dotenv

load_dotenv(override=True)

api_key = os.getenv("DATABENTO_API_KEY")

if not api_key:
    raise RuntimeError("Databento API key missing")

client = db.Historical(key=api_key)

output = Path("data/live/futures/test")
output.mkdir(parents=True, exist_ok=True)

symbols = [
    "ES.c.0",
    "NQ.c.0",
    "GC.n.0",
    "SI.n.0",
    "CL.c.0",
    "NG.c.0",
]

MAX_TOTAL_COST = 0.10
total_estimated_cost = 0.0

for schema in ["definition", "statistics"]:

    print("\n" + "=" * 70)
    print("Testing schema:", schema)
    print("=" * 70)

    params = {
        "dataset": "GLBX.MDP3",
        "symbols": symbols,
        "stype_in": "continuous",
        "schema": schema,
        "start": "2026-12-04T00:00:00Z",
        "end": "2026-12-05T00:00:00Z",
    }

    try:
        cost = client.metadata.get_cost(**params)

        print(f"Estimated cost: ${cost:.6f}")

        if not 0 <= cost <= (
            MAX_TOTAL_COST - total_estimated_cost
        ):
            print("Skipped: cost guard")
            continue

        total_estimated_cost += cost

        data = client.timeseries.get_range(**params)

        df = data.to_df()

        print("Records:", len(df))
        print("Columns:", df.columns.tolist())

        if df.empty:
            print("No records returned")
            continue

        if schema == "definition":

            columns = [
                "symbol",
                "raw_symbol",
                "instrument_id",
                "expiration",
                "activation",
                "min_price_increment",
                "unit_of_measure_qty",
                "contract_multiplier",
                "exchange",
                "currency",
            ]

        else:

            columns = [
                "symbol",
                "instrument_id",
                "stat_type",
                "price",
                "quantity",
                "ts_ref",
            ]

        available = [
            col for col in columns
            if col in df.columns
        ]

        if available:
            print(df[available].tail(30).to_string())

        if "stat_type" in df.columns:
            print("\nStatistics type counts:")
            print(df["stat_type"].value_counts())

        filename = output / f"{schema}_test.csv"

        df.to_csv(filename)

        print("\nSaved:", filename)

    except Exception as exc:
        print(f"{schema} test failed: {exc}")

print(
    "\nTotal estimated request cost:",
    f"${total_estimated_cost:.6f}"
)

print("TEST COMPLETED")