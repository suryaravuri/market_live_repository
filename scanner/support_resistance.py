from pathlib import Path
import pandas as pd
import numpy as np

# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(r"C:\StockScanner")

INPUT_DIR = BASE_DIR / "stocks_data"

OUTPUT_DIR = BASE_DIR / "data" / "support_resistance"

SYMBOL = "AAPL"

TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]

# Number of candles on each side to confirm a swing
PIVOT_WINDOW = 5


# ==========================================
# LOAD STOCK DATA
# ==========================================

def load_stock_data(symbol, timeframe):

    file_path = INPUT_DIR / f"{symbol}_{timeframe}.csv"

    if not file_path.exists():
        print(f"WARNING: Missing file: {file_path}")
        return None

    df = pd.read_csv(file_path)

    required_columns = ["high", "low", "close"]

    # Handle capitalization differences
    df.columns = df.columns.str.lower()

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        print(f"ERROR: Missing columns {missing} in {file_path}")
        return None

    for col in required_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=required_columns).reset_index(drop=True)

    if df.empty:
        print(f"WARNING: No valid price data in {file_path}")
        return None

    return df


# ==========================================
# DETECT SWING HIGHS AND LOWS
# ==========================================

def detect_swing_points(df, window=5):

    df = df.copy()

    df["SWING_HIGH"] = False
    df["SWING_LOW"] = False

    for i in range(window, len(df) - window):

        current_high = df.loc[i, "high"]
        current_low = df.loc[i, "low"]

        previous_highs = df.loc[
            i - window:i - 1, "high"
        ]

        next_highs = df.loc[
            i + 1:i + window, "high"
        ]

        previous_lows = df.loc[
            i - window:i - 1, "low"
        ]

        next_lows = df.loc[
            i + 1:i + window, "low"
        ]

        if (
            current_high > previous_highs.max()
            and current_high > next_highs.max()
        ):
            df.loc[i, "SWING_HIGH"] = True

        if (
            current_low < previous_lows.min()
            and current_low < next_lows.min()
        ):
            df.loc[i, "SWING_LOW"] = True

    return df


# ==========================================
# PROCESS AAPL
# ==========================================

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 55)
    print("AAPL SUPPORT & RESISTANCE - PHASE 1")
    print("=" * 55)

    for timeframe in TIMEFRAMES:

        print(f"\nProcessing AAPL - {timeframe}")

        df = load_stock_data(SYMBOL, timeframe)

        if df is None:
            continue

        df = detect_swing_points(
            df,
            window=PIVOT_WINDOW
        )

        swing_highs = df[df["SWING_HIGH"]].copy()
        swing_lows = df[df["SWING_LOW"]].copy()

        output_columns = [
            col for col in [
                "timestamp", "datetime", "date",
                "open", "high", "low", "close", "volume",
                "SWING_HIGH", "SWING_LOW"
            ]
            if col in df.columns
        ]

        output_file = (
            OUTPUT_DIR /
            f"{SYMBOL}_{timeframe}_swing_points.csv"
        )

        df[output_columns].to_csv(output_file, index=False)

        print(f"Total candles : {len(df)}")
        print(f"Swing highs   : {len(swing_highs)}")
        print(f"Swing lows    : {len(swing_lows)}")
        print(f"Saved         : {output_file}")

    print("\n" + "=" * 55)
    print("PHASE 1 COMPLETED")
    print("=" * 55)


if __name__ == "__main__":
    main()