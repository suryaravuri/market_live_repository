import os
import pandas as pd

# ============================================================
# SUPPORT & RESISTANCE - PHASE 2
# READ-ONLY INPUTS / SEPARATE OUTPUTS
# ============================================================

BASE_DIR = r"C:\StockScanner"

INPUT_DIR = os.path.join(
    BASE_DIR, "data", "support_resistance"
)

OUTPUT_DIR = os.path.join(
    INPUT_DIR, "zones"
)

SYMBOL = "AAPL"

TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]

# Maximum percentage distance from the cluster anchor
CLUSTER_TOLERANCE = 0.003

os.makedirs(OUTPUT_DIR, exist_ok=True)


def get_timestamp_column(df):
    for col in ["timestamp", "datetime", "date"]:
        if col in df.columns:
            return col

    raise ValueError("No timestamp/datetime/date column found")


def get_swing_flags(series):
    """Convert swing indicator values into Boolean flags."""

    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)

    if pd.api.types.is_numeric_dtype(series):
        return series.fillna(0) != 0

    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes"])
    )


def build_zones(points, zone_type, timeframe):

    if points.empty:
        return []

    points = points.sort_values("PRICE").reset_index(drop=True)

    clusters = []
    current_cluster = []
    anchor = None

    for _, point in points.iterrows():

        price = float(point["PRICE"])

        if anchor is None:
            current_cluster = [point]
            anchor = price

        elif abs(price - anchor) / abs(anchor) <= CLUSTER_TOLERANCE:
            current_cluster.append(point)

        else:
            clusters.append(current_cluster)
            current_cluster = [point]
            anchor = price

    if current_cluster:
        clusters.append(current_cluster)

    results = []

    for cluster in clusters:

        cluster_df = pd.DataFrame(cluster)

        prices = cluster_df["PRICE"]

        price_min = prices.min()
        price_max = prices.max()
        price_mid = prices.mean()

        # Small padding ensures single-touch zones
        # also have a measurable price range.
        padding = price_mid * CLUSTER_TOLERANCE / 2

        lower = price_min - padding
        upper = price_max + padding

        touches = len(cluster_df)

        if touches >= 5:
            strength = "Strong"
        elif touches >= 3:
            strength = "Moderate"
        else:
            strength = "Weak"

        results.append({
            "SYMBOL": SYMBOL,
            "TIMEFRAME": timeframe,
            "ZONE_TYPE": zone_type,
            "ZONE_LOWER": round(lower, 4),
            "ZONE_UPPER": round(upper, 4),
            "ZONE_MID": round(price_mid, 4),
            "TOUCH_COUNT": touches,
            "FIRST_TOUCH": cluster_df["DATE"].min(),
            "LAST_TOUCH": cluster_df["DATE"].max(),
            "STRENGTH": strength
        })

    return results


def process_timeframe(timeframe):

    filename = f"{SYMBOL}_{timeframe}_swing_points.csv"

    input_path = os.path.join(INPUT_DIR, filename)

    if not os.path.exists(input_path):
        print(f"ERROR: Missing input: {input_path}")
        return

    print(f"\nProcessing {SYMBOL} - {timeframe}")

    # READ ONLY: Never write to the input file.
    df = pd.read_csv(input_path)

    df.columns = df.columns.str.lower()

    required = [
        "high", "low", "swing_high", "swing_low"
    ]

    missing = [col for col in required if col not in df.columns]

    if missing:
        print(f"ERROR: Missing columns: {missing}")
        return

    timestamp_col = get_timestamp_column(df)

    df["high"] = pd.to_numeric(df["high"], errors="coerce")
    df["low"] = pd.to_numeric(df["low"], errors="coerce")

    df["_DATE"] = pd.to_datetime(
        df[timestamp_col], errors="coerce", utc=True
    )

    high_flags = get_swing_flags(df["swing_high"])
    low_flags = get_swing_flags(df["swing_low"])

    highs = df.loc[
        high_flags & df["high"].notna() & df["_DATE"].notna(),
        ["high", "_DATE"]
    ].copy()

    lows = df.loc[
        low_flags & df["low"].notna() & df["_DATE"].notna(),
        ["low", "_DATE"]
    ].copy()

    highs.columns = ["PRICE", "DATE"]
    lows.columns = ["PRICE", "DATE"]

    resistance = build_zones(
        highs, "RESISTANCE", timeframe
    )

    support = build_zones(
        lows, "SUPPORT", timeframe
    )

    zones = support + resistance

    if not zones:
        print("WARNING: No zones detected.")
        return

    result = pd.DataFrame(zones)

    result = result.sort_values(
        ["ZONE_TYPE", "ZONE_MID"]
    ).reset_index(drop=True)

    output_path = os.path.join(
        OUTPUT_DIR,
        f"{SYMBOL}_{timeframe}_zones.csv"
    )

    # New output filename; input remains untouched.
    result.to_csv(output_path, index=False)

    print(f"Swing highs: {len(highs)}")
    print(f"Swing lows : {len(lows)}")
    print(f"Support zones: {len(support)}")
    print(f"Resistance zones: {len(resistance)}")
    print(f"Saved: {output_path}")


def main():

    print("=" * 60)
    print("SUPPORT & RESISTANCE - PHASE 2")
    print("=" * 60)

    print("Input mode : READ ONLY")
    print(f"Tolerance  : {CLUSTER_TOLERANCE * 100:.2f}%")

    for timeframe in TIMEFRAMES:
        process_timeframe(timeframe)

    print("\n" + "=" * 60)
    print("PHASE 2 PROCESSING COMPLETED")
    print("=" * 60)


if __name__ == "__main__":
    main()