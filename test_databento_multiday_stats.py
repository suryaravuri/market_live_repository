import os
from pathlib import Path

import databento as db
import pandas as pd
from dotenv import load_dotenv

from live_market.futures.futures_config import (
    CONTINUOUS_SYMBOLS,
)

load_dotenv(override=True)

api_key = os.getenv("DATABENTO_API_KEY")

if not api_key:
    raise RuntimeError("Databento API key missing")

client = db.Historical(key=api_key)

MAX_TOTAL_COST = 0.10
total_cost = 0.0

output = Path("data/live/futures/test")
output.mkdir(parents=True, exist_ok=True)

for schema in ["definition", "statistics"]:

    params = {
        "dataset": "GLBX.MDP3",
        "symbols": CONTINUOUS_SYMBOLS,
        "stype_in": "continuous",
        "schema": schema,
        "start": "2026-12-01T00:00:00Z",
        "end": "2026-12-07T00:00:00Z",
    }

    cost = client.metadata.get_cost(**params)

    print("\nSchema:", schema)
    print(f"Estimated cost: ${cost:.6f}")

    if not 0 <= cost <= MAX_TOTAL_COST - total_cost:
        print("Cost guard rejected request")
        continue

    total_cost += cost

    data = client.timeseries.get_range(**params)
    df = data.to_df().reset_index()

    print("Records:", len(df))

    if df.empty:
        continue

    if schema == "definition":

        columns = [
            "symbol",
            "raw_symbol",
            "instrument_id",
            "expiration",
            "min_price_increment",
            "unit_of_measure_qty",
        ]

        latest = (
            df.sort_values("ts_recv")
            .drop_duplicates(
                ["symbol", "instrument_id"],
                keep="last",
            )
        )

        print(latest[columns].to_string(index=False))

    else:

        df["quantity"] = df["quantity"].astype("Int64")

        df["quantity"] = df["quantity"].mask(
            df["quantity"] == 9223372036854775807
        )

        selected = df[
            df["stat_type"].isin([3, 6, 9])
        ].copy()

        oi = selected[
            (selected["stat_type"] == 9)
            & selected["quantity"].notna()
            & selected["ts_ref"].notna()
        ]

        print("\nOpen interest coverage:")

        print(
            oi.groupby("symbol").agg(
                records=("quantity", "count"),
                reporting_dates=("ts_ref", "nunique"),
                first_date=("ts_ref", "min"),
                last_date=("ts_ref", "max"),
            ).to_string()
        )

        selected.to_csv(
            output / "daily_statistics.csv",
            index=False,
        )

    df.to_csv(
        output / f"{schema}_multiday.csv",
        index=False,
    )

print(f"\nTotal estimated cost: ${total_cost:.6f}")
print("MULTI-DAY TEST COMPLETED")
