"""Phase 2C - Swing-point coverage validation (read-only inputs).

Checks whether each detected swing high/low is contained in at least one
same-timeframe resistance/support zone. It does not modify swing or zone CSVs.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys
from typing import Iterable

import pandas as pd

DEFAULT_BASE_DIR = Path(r"C:\StockScanner\data\support_resistance")
TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]
SWING_REQUIRED = ["timestamp", "high", "low", "SWING_HIGH", "SWING_LOW"]
ZONE_REQUIRED = ["SYMBOL", "TIMEFRAME", "ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER"]

COVERAGE_COLUMNS = [
    "SYMBOL", "TIMEFRAME", "SWING_TYPE", "TIMESTAMP", "SWING_PRICE",
    "COVERED", "MATCHING_ZONE_COUNT", "MATCHING_ZONE_ROWS",
    "MATCHING_ZONE_BOUNDS", "COVERAGE_STATUS",
]
SUMMARY_COLUMNS = [
    "SYMBOL", "TIMEFRAME", "SWING_TYPE", "TOTAL_SWINGS", "COVERED_SWINGS",
    "UNCOVERED_SWINGS", "MULTIPLE_ZONE_SWINGS", "COVERAGE_PERCENT",
]


def parse_bool_series(series: pd.Series, column_name: str) -> pd.Series:
    """Normalize CSV boolean values; reject ambiguous values instead of guessing."""
    truthy = {"true", "1", "yes", "y"}
    falsy = {"false", "0", "no", "n", ""}

    def convert(value):
        if pd.isna(value):
            return False
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        text = str(value).strip().lower()
        if text in truthy:
            return True
        if text in falsy:
            return False
        raise ValueError(f"Unexpected value {value!r} in {column_name}")

    return series.map(convert)


def validate_required_columns(df: pd.DataFrame, required: Iterable[str], filepath: Path) -> None:
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"{filepath.name}: missing required columns: {missing}")


def load_swing_points(filepath: Path) -> pd.DataFrame:
    df = pd.read_csv(filepath)
    validate_required_columns(df, SWING_REQUIRED, filepath)
    df = df.copy()
    df["SWING_HIGH"] = parse_bool_series(df["SWING_HIGH"], "SWING_HIGH")
    df["SWING_LOW"] = parse_bool_series(df["SWING_LOW"], "SWING_LOW")
    df["high"] = pd.to_numeric(df["high"], errors="coerce")
    df["low"] = pd.to_numeric(df["low"], errors="coerce")
    df["timestamp"] = df["timestamp"].astype(str)

    bad_high = df["SWING_HIGH"] & (df["high"].isna() | ~df["high"].map(math.isfinite))
    bad_low = df["SWING_LOW"] & (df["low"].isna() | ~df["low"].map(math.isfinite))
    if bad_high.any() or bad_low.any():
        raise ValueError(f"{filepath.name}: swing flag has a missing/non-finite price")
    # A candle may legitimately qualify as both a swing high and swing low
    # (for example, an outside-range candle); validate each flag independently.
    return df


def load_zones(filepath: Path, symbol: str, timeframe: str) -> pd.DataFrame:
    df = pd.read_csv(filepath)
    validate_required_columns(df, ZONE_REQUIRED, filepath)
    df = df.copy()
    df["_SOURCE_ROW"] = df.index + 2  # CSV line number including header
    df["ZONE_TYPE"] = df["ZONE_TYPE"].astype(str).str.strip().str.upper()
    df["SYMBOL"] = df["SYMBOL"].astype(str).str.strip().str.upper()
    df["TIMEFRAME"] = df["TIMEFRAME"].astype(str).str.strip()
    for column in ("ZONE_LOWER", "ZONE_UPPER"):
        df[column] = pd.to_numeric(df[column], errors="coerce")

    if not df["SYMBOL"].eq(symbol.upper()).all():
        raise ValueError(f"{filepath.name}: SYMBOL values do not all match {symbol}")
    if not df["TIMEFRAME"].eq(timeframe).all():
        raise ValueError(f"{filepath.name}: TIMEFRAME values do not all match {timeframe}")
    if not df["ZONE_TYPE"].isin(["SUPPORT", "RESISTANCE"]).all():
        raise ValueError(f"{filepath.name}: ZONE_TYPE must be SUPPORT or RESISTANCE")
    valid_bounds = (
        df["ZONE_LOWER"].notna()
        & df["ZONE_UPPER"].notna()
        & df["ZONE_LOWER"].map(math.isfinite)
        & df["ZONE_UPPER"].map(math.isfinite)
        & (df["ZONE_LOWER"] < df["ZONE_UPPER"])
    )
    if not valid_bounds.all():
        raise ValueError(f"{filepath.name}: invalid zone lower/upper boundaries")
    return df


def analyze_one_type(symbol: str, timeframe: str, swing_df: pd.DataFrame,
                     zones_df: pd.DataFrame, swing_type: str) -> list[dict]:
    if swing_type == "SWING_HIGH":
        price_column, zone_type = "high", "RESISTANCE"
    else:
        price_column, zone_type = "low", "SUPPORT"

    matching_zones = zones_df[zones_df["ZONE_TYPE"] == zone_type]
    records = []
    selected = swing_df[swing_df[swing_type]]

    for source_index, swing in selected.iterrows():
        price = float(swing[price_column])
        matches = matching_zones[
            (matching_zones["ZONE_LOWER"] <= price)
            & (price <= matching_zones["ZONE_UPPER"])
        ]
        zone_rows = matches["_SOURCE_ROW"].astype(int).tolist()
        zone_bounds = [
            f"{float(row.ZONE_LOWER):.4f}-{float(row.ZONE_UPPER):.4f}"
            for row in matches.itertuples(index=False)
        ]
        count = len(matches)
        records.append({
            "SYMBOL": symbol.upper(),
            "TIMEFRAME": timeframe,
            "SWING_TYPE": swing_type,
            "TIMESTAMP": swing["timestamp"],
            "SWING_PRICE": price,
            "COVERED": count >= 1,
            "MATCHING_ZONE_COUNT": count,
            "MATCHING_ZONE_ROWS": ";".join(map(str, zone_rows)),
            "MATCHING_ZONE_BOUNDS": ";".join(zone_bounds),
            "COVERAGE_STATUS": "UNCOVERED" if count == 0 else ("MULTIPLE_ZONES" if count > 1 else "COVERED"),
            "_SWING_SOURCE_ROW": int(source_index) + 2,
        })
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Phase 2C swing-point coverage validation")
    parser.add_argument("--symbol", default="AAPL", help="Stock symbol (default: AAPL)")
    parser.add_argument("--base-dir", type=Path, default=DEFAULT_BASE_DIR,
                        help=r"Support/resistance data directory (default: C:\StockScanner\data\support_resistance)")
    parser.add_argument("--timeframes", nargs="+", default=TIMEFRAMES, choices=TIMEFRAMES,
                        help="Timeframes to validate (default: all six)")
    args = parser.parse_args()

    base_dir = args.base_dir
    swing_dir = base_dir
    zone_dir = base_dir / "zones"
    output_dir = base_dir / "validation"
    output_dir.mkdir(parents=True, exist_ok=True)

    all_records: list[dict] = []
    summary_records: list[dict] = []
    failures: list[str] = []

    print("=" * 68)
    print("SUPPORT & RESISTANCE - PHASE 2C SWING-POINT COVERAGE VALIDATION")
    print("=" * 68)
    print(f"Symbol       : {args.symbol.upper()}")
    print(f"Data folder  : {base_dir}")
    print("Input mode   : READ ONLY (swing and zone CSVs are never modified)")

    for timeframe in args.timeframes:
        swing_file = swing_dir / f"{args.symbol.upper()}_{timeframe}_swing_points.csv"
        zone_file = zone_dir / f"{args.symbol.upper()}_{timeframe}_zones.csv"
        try:
            if not swing_file.exists():
                raise FileNotFoundError(f"Missing swing file: {swing_file}")
            if not zone_file.exists():
                raise FileNotFoundError(f"Missing zone file: {zone_file}")

            swings = load_swing_points(swing_file)
            zones = load_zones(zone_file, args.symbol, timeframe)
            timeframe_records = []
            for swing_type in ("SWING_HIGH", "SWING_LOW"):
                records = analyze_one_type(args.symbol, timeframe, swings, zones, swing_type)
                timeframe_records.extend(records)
                total = len(records)
                covered = sum(bool(row["COVERED"]) for row in records)
                uncovered = total - covered
                multiple = sum(row["MATCHING_ZONE_COUNT"] > 1 for row in records)
                summary_records.append({
                    "SYMBOL": args.symbol.upper(),
                    "TIMEFRAME": timeframe,
                    "SWING_TYPE": swing_type,
                    "TOTAL_SWINGS": total,
                    "COVERED_SWINGS": covered,
                    "UNCOVERED_SWINGS": uncovered,
                    "MULTIPLE_ZONE_SWINGS": multiple,
                    "COVERAGE_PERCENT": round((covered / total * 100), 2) if total else 0.0,
                })
            all_records.extend(timeframe_records)
            high_summary = next(x for x in summary_records if x["TIMEFRAME"] == timeframe and x["SWING_TYPE"] == "SWING_HIGH")
            low_summary = next(x for x in summary_records if x["TIMEFRAME"] == timeframe and x["SWING_TYPE"] == "SWING_LOW")
            print(f"\n{timeframe:>3} | Highs {high_summary['COVERED_SWINGS']}/{high_summary['TOTAL_SWINGS']} covered"
                  f" | Lows {low_summary['COVERED_SWINGS']}/{low_summary['TOTAL_SWINGS']} covered"
                  f" | Multiple-zone swings: {high_summary['MULTIPLE_ZONE_SWINGS'] + low_summary['MULTIPLE_ZONE_SWINGS']}")
        except Exception as exc:
            failures.append(f"{timeframe}: {exc}")
            print(f"\n{timeframe:>3} | ERROR: {exc}")

    coverage_df = pd.DataFrame(all_records, columns=COVERAGE_COLUMNS + ["_SWING_SOURCE_ROW"])
    summary_df = pd.DataFrame(summary_records, columns=SUMMARY_COLUMNS)
    uncovered_df = coverage_df[coverage_df["COVERAGE_STATUS"] == "UNCOVERED"].copy()
    multiple_df = coverage_df[coverage_df["COVERAGE_STATUS"] == "MULTIPLE_ZONES"].copy()

    # Keep the original swing CSV row number in detailed outputs for traceability.
    coverage_df = coverage_df.rename(columns={"_SWING_SOURCE_ROW": "SWING_CSV_ROW"})
    uncovered_df = uncovered_df.rename(columns={"_SWING_SOURCE_ROW": "SWING_CSV_ROW"})
    multiple_df = multiple_df.rename(columns={"_SWING_SOURCE_ROW": "SWING_CSV_ROW"})

    prefix = args.symbol.upper()
    outputs = {
        f"{prefix}_swing_coverage_report.csv": coverage_df,
        f"{prefix}_swing_coverage_summary.csv": summary_df,
        f"{prefix}_uncovered_swings.csv": uncovered_df,
        f"{prefix}_multiple_zone_coverage.csv": multiple_df,
    }
    for filename, dataframe in outputs.items():
        dataframe.to_csv(output_dir / filename, index=False)
        print(f"Saved: {output_dir / filename}")

    print("\n" + "=" * 68)
    print("PHASE 2C SUMMARY")
    print("=" * 68)
    total_swings = int(summary_df["TOTAL_SWINGS"].sum()) if not summary_df.empty else 0
    total_covered = int(summary_df["COVERED_SWINGS"].sum()) if not summary_df.empty else 0
    total_uncovered = int(summary_df["UNCOVERED_SWINGS"].sum()) if not summary_df.empty else 0
    total_multiple = int(summary_df["MULTIPLE_ZONE_SWINGS"].sum()) if not summary_df.empty else 0
    pct = (total_covered / total_swings * 100) if total_swings else 0.0
    print(f"Timeframes processed : {len(args.timeframes) - len(failures)}/{len(args.timeframes)}")
    print(f"Total swing points   : {total_swings}")
    print(f"Covered swing points : {total_covered}")
    print(f"Uncovered swings     : {total_uncovered}")
    print(f"Multiple-zone swings : {total_multiple}")
    print(f"Overall coverage     : {pct:.2f}%")
    if failures:
        print("\nERRORS - review before accepting Phase 2C:")
        for failure in failures:
            print(f" - {failure}")
        return 1
    if total_swings == 0:
        print("\nWARNING: No swing points were found. Check input data before accepting results.")
        return 2
    print("\nSUCCESS: Phase 2C validation completed. Review the CSV reports before approval.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
