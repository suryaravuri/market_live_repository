import pandas as pd

FILE = (
    "data/live/futures/test/"
    "statistics_test.csv"
)

df = pd.read_csv(
    FILE,
    dtype={"quantity": "Int64"},
)

UNDEFINED_INT64 = 9223372036854775807

df["quantity"] = df["quantity"].mask(
    df["quantity"] == UNDEFINED_INT64
)

columns = [
    "symbol",
    "instrument_id",
    "ts_recv",
    "ts_ref",
    "price",
    "quantity",
    "stat_flags",
    "update_action",
]

columns = [
    c for c in columns
    if c in df.columns
]

for stat_type, name in [
    (9, "OPEN INTEREST"),
    (6, "CLEARED VOLUME"),
    (3, "SETTLEMENT PRICE"),
]:
    print("\n" + "=" * 80)
    print(name)
    print("=" * 80)

    records = df[df["stat_type"] == stat_type]

    print(records[columns].to_string(index=False))

    print("\nRecords:", len(records))
    print(
        "Unique instruments:",
        records["symbol"].nunique()
    )