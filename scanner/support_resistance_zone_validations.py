"""Read-only Phase 2A/2B validation for support/resistance zones.

Input swing-point and zone CSV files are never modified. All reports are written
under data/support_resistance/validation/.
"""
from __future__ import annotations

from pathlib import Path
import math
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
BASE_DIR = PROJECT_DIR / "data" / "support_resistance"
SWING_DIR = BASE_DIR
ZONE_DIR = BASE_DIR / "zones"
OUTPUT_DIR = BASE_DIR / "validation"
SYMBOL = "AAPL"
TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]

SWING_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume", "SWING_HIGH", "SWING_LOW"]
ZONE_COLUMNS = ["SYMBOL", "TIMEFRAME", "ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "TOUCH_COUNT", "FIRST_TOUCH", "LAST_TOUCH", "STRENGTH"]
QUALITY_COLUMNS = ["SYMBOL", "TIMEFRAME", "ZONE_INDEX", "ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "ZONE_WIDTH", "ZONE_WIDTH_PCT", "TOUCH_COUNT", "STRENGTH", "STATUS", "ISSUES"]
OVERLAP_COLUMNS = ["SYMBOL", "TIMEFRAME", "ZONE_TYPE", "ZONE_INDEX_A", "ZONE_INDEX_B", "A_LOWER", "A_UPPER", "B_LOWER", "B_UPPER", "OVERLAP_LOWER", "OVERLAP_UPPER", "OVERLAP_WIDTH", "OVERLAP_PCT_SMALLER_ZONE", "CLASSIFICATION"]
SUMMARY_COLUMNS = ["TIMEFRAME", "SWING_STATUS", "CANDLES", "SWING_HIGHS", "SWING_LOWS", "TOTAL_ZONES", "PASSED", "FAILED", "OVERLAP_PAIRS", "STATUS", "ERROR"]
OVERLAP_SUMMARY_COLUMNS = ["TIMEFRAME", "ZONE_TYPE", "CLASSIFICATION", "PAIR_COUNT"]


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    result.columns = [str(c).strip().upper() for c in result.columns]
    return result


def _parse_bool_flags(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    values = series.astype(str).str.strip().str.lower()
    mapping = {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False}
    parsed = values.map(mapping)
    if parsed.isna().any():
        bad = sorted(values[parsed.isna()].unique().tolist())
        raise ValueError(f"Invalid Boolean flag values: {bad}")
    return parsed.astype(bool)


def validate_swings(filepath: Path) -> dict:
    df = _normalise_columns(pd.read_csv(filepath))
    missing = [c for c in SWING_COLUMNS if c.upper() not in df.columns]
    if missing:
        raise ValueError(f"Missing swing columns: {missing}")
    high_flags = _parse_bool_flags(df["SWING_HIGH"])
    low_flags = _parse_bool_flags(df["SWING_LOW"])
    return {"CANDLES": len(df), "SWING_HIGHS": int(high_flags.sum()), "SWING_LOWS": int(low_flags.sum())}


def validate_zones(filepath: Path, timeframe: str) -> tuple[pd.DataFrame, list[dict]]:
    df = _normalise_columns(pd.read_csv(filepath))
    missing = [c for c in ZONE_COLUMNS if c.upper() not in df.columns]
    if missing:
        raise ValueError(f"Missing zone columns: {missing}")

    results: list[dict] = []
    for original_index, row in df.iterrows():
        issues: list[str] = []
        lower = pd.to_numeric(pd.Series([row["ZONE_LOWER"]]), errors="coerce").iloc[0]
        upper = pd.to_numeric(pd.Series([row["ZONE_UPPER"]]), errors="coerce").iloc[0]
        mid = pd.to_numeric(pd.Series([row["ZONE_MID"]]), errors="coerce").iloc[0]
        touches = pd.to_numeric(pd.Series([row["TOUCH_COUNT"]]), errors="coerce").iloc[0]
        zone_type = str(row["ZONE_TYPE"]).strip().upper()
        strength = str(row["STRENGTH"]).strip().upper()
        symbol = str(row["SYMBOL"]).strip().upper()
        row_timeframe = str(row["TIMEFRAME"]).strip().lower()

        if any(pd.isna(v) or not math.isfinite(float(v)) for v in (lower, upper, mid)):
            issues.append("Invalid or non-finite zone price")
        elif lower >= upper:
            issues.append("Invalid zone boundaries: lower must be below upper")
        elif not (lower <= mid <= upper):
            # The generator defines ZONE_MID as the mean swing price; it is
            # not necessarily the arithmetic midpoint of the padded bounds.
            issues.append("Zone midpoint is outside zone boundaries")

        width = width_pct = None
        if pd.notna(lower) and pd.notna(upper) and math.isfinite(float(lower)) and math.isfinite(float(upper)) and lower < upper:
            width = float(upper - lower)
            if pd.notna(mid) and mid > 0:
                width_pct = width / float(mid) * 100

        if pd.isna(touches) or not math.isfinite(float(touches)) or touches < 1 or not float(touches).is_integer():
            issues.append("Touch count must be a positive integer")
        if zone_type not in {"SUPPORT", "RESISTANCE"}:
            issues.append("Invalid zone type")
        if strength not in {"WEAK", "MODERATE", "STRONG"}:
            issues.append("Unknown strength classification")
        elif pd.notna(touches) and touches >= 1:
            expected = "STRONG" if touches >= 5 else "MODERATE" if touches >= 3 else "WEAK"
            if strength != expected:
                issues.append(f"Strength does not match generator thresholds (expected {expected})")
        if symbol != SYMBOL:
            issues.append(f"Unexpected symbol: {symbol}")
        if row_timeframe != timeframe:
            issues.append(f"TIMEFRAME value mismatch: {row_timeframe}")

        first = pd.to_datetime(row["FIRST_TOUCH"], errors="coerce", utc=True)
        last = pd.to_datetime(row["LAST_TOUCH"], errors="coerce", utc=True)
        if pd.isna(first) or pd.isna(last):
            issues.append("Invalid first/last touch date")
        elif first > last:
            issues.append("FIRST_TOUCH is later than LAST_TOUCH")

        results.append({
            "SYMBOL": symbol, "TIMEFRAME": timeframe, "ZONE_INDEX": int(original_index),
            "ZONE_TYPE": zone_type, "ZONE_LOWER": lower, "ZONE_UPPER": upper,
            "ZONE_MID": mid, "ZONE_WIDTH": width, "ZONE_WIDTH_PCT": width_pct,
            "TOUCH_COUNT": touches, "STRENGTH": strength,
            "STATUS": "PASS" if not issues else "FAIL", "ISSUES": "; ".join(issues),
        })
    return df, results


def detect_zone_overlaps(zones: pd.DataFrame, timeframe: str) -> list[dict]:
    """Find positive-width overlaps among zones of the same type/timeframe."""
    rows: list[dict] = []
    for zone_type in ("SUPPORT", "RESISTANCE"):
        subset = zones[zones["ZONE_TYPE"].astype(str).str.upper() == zone_type].copy()
        subset["ZONE_INDEX"] = subset.index  # preserve original CSV row index
        subset["ZONE_LOWER"] = pd.to_numeric(subset["ZONE_LOWER"], errors="coerce")
        subset["ZONE_UPPER"] = pd.to_numeric(subset["ZONE_UPPER"], errors="coerce")
        subset = subset.dropna(subset=["ZONE_LOWER", "ZONE_UPPER"])
        subset = subset[(subset["ZONE_LOWER"] < subset["ZONE_UPPER"])].reset_index(drop=True)

        for i in range(len(subset)):
            a = subset.iloc[i]
            for j in range(i + 1, len(subset)):
                b = subset.iloc[j]
                overlap_lower = max(float(a["ZONE_LOWER"]), float(b["ZONE_LOWER"]))
                overlap_upper = min(float(a["ZONE_UPPER"]), float(b["ZONE_UPPER"]))
                overlap_width = overlap_upper - overlap_lower
                if overlap_width <= 0:  # touching at one edge is not an overlap
                    continue

                a_lo, a_hi = float(a["ZONE_LOWER"]), float(a["ZONE_UPPER"])
                b_lo, b_hi = float(b["ZONE_LOWER"]), float(b["ZONE_UPPER"])
                exact = math.isclose(a_lo, b_lo, rel_tol=1e-10, abs_tol=1e-9) and math.isclose(a_hi, b_hi, rel_tol=1e-10, abs_tol=1e-9)
                if exact:
                    classification = "EXACT_DUPLICATE"
                elif (a_lo <= b_lo and a_hi >= b_hi) or (b_lo <= a_lo and b_hi >= a_hi):
                    classification = "CONTAINMENT"
                else:
                    classification = "PARTIAL_OVERLAP"
                smaller_width = min(a_hi - a_lo, b_hi - b_lo)
                rows.append({
                    "SYMBOL": SYMBOL, "TIMEFRAME": timeframe, "ZONE_TYPE": zone_type,
                    "ZONE_INDEX_A": int(a["ZONE_INDEX"]), "ZONE_INDEX_B": int(b["ZONE_INDEX"]),
                    "A_LOWER": a_lo, "A_UPPER": a_hi, "B_LOWER": b_lo, "B_UPPER": b_hi,
                    "OVERLAP_LOWER": overlap_lower, "OVERLAP_UPPER": overlap_upper,
                    "OVERLAP_WIDTH": overlap_width,
                    "OVERLAP_PCT_SMALLER_ZONE": overlap_width / smaller_width * 100 if smaller_width else None,
                    "CLASSIFICATION": classification,
                })
    return rows


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print("\n" + "=" * 72)
    print("AAPL SUPPORT & RESISTANCE - PHASE 2A / 2B VALIDATION")
    print("READ-ONLY INPUTS | STRUCTURAL QUALITY + OVERLAP DETECTION")
    print("=" * 72)

    quality_rows: list[dict] = []
    summary_rows: list[dict] = []
    overlap_rows: list[dict] = []

    for timeframe in TIMEFRAMES:
        print(f"\nProcessing {timeframe}...")
        swing_file = SWING_DIR / f"{SYMBOL}_{timeframe}_swing_points.csv"
        zone_file = ZONE_DIR / f"{SYMBOL}_{timeframe}_zones.csv"
        record = {"TIMEFRAME": timeframe, "SWING_STATUS": "NOT_CHECKED", "CANDLES": 0, "SWING_HIGHS": 0, "SWING_LOWS": 0, "TOTAL_ZONES": 0, "PASSED": 0, "FAILED": 0, "OVERLAP_PAIRS": 0, "STATUS": "FAIL", "ERROR": ""}
        errors: list[str] = []

        if swing_file.exists():
            try:
                swing_stats = validate_swings(swing_file)
                record.update(swing_stats)
                record["SWING_STATUS"] = "PASS"
            except Exception as exc:
                record["SWING_STATUS"] = "FAIL"
                errors.append(f"Swing validation: {type(exc).__name__}: {exc}")
        else:
            record["SWING_STATUS"] = "MISSING"
            errors.append(f"Missing swing file: {swing_file.name}")

        if zone_file.exists():
            try:
                zones, results = validate_zones(zone_file, timeframe)
                quality_rows.extend(results)
                overlaps = detect_zone_overlaps(zones, timeframe)
                overlap_rows.extend(overlaps)
                record["TOTAL_ZONES"] = len(zones)
                record["PASSED"] = sum(r["STATUS"] == "PASS" for r in results)
                record["FAILED"] = sum(r["STATUS"] == "FAIL" for r in results)
                record["OVERLAP_PAIRS"] = len(overlaps)
            except Exception as exc:
                errors.append(f"Zone validation: {type(exc).__name__}: {exc}")
        else:
            errors.append(f"Missing zone file: {zone_file.name}")

        record["ERROR"] = " | ".join(errors)
        record["STATUS"] = "PASS" if not errors and record["FAILED"] == 0 else "FAIL"
        summary_rows.append(record)
        print(f"Swing file: {record['SWING_STATUS']} | Zones: {record['TOTAL_ZONES']} | Passed: {record['PASSED']} | Failed: {record['FAILED']} | Overlap pairs: {record['OVERLAP_PAIRS']}")
        if errors:
            for error in errors:
                print(f"ERROR: {error}")

    quality_df = pd.DataFrame(quality_rows, columns=QUALITY_COLUMNS)
    summary_df = pd.DataFrame(summary_rows, columns=SUMMARY_COLUMNS)
    overlap_df = pd.DataFrame(overlap_rows, columns=OVERLAP_COLUMNS)

    overlap_summary_rows = []
    if not overlap_df.empty:
        grouped = overlap_df.groupby(["TIMEFRAME", "ZONE_TYPE", "CLASSIFICATION"]).size()
        overlap_summary_rows = [{"TIMEFRAME": k[0], "ZONE_TYPE": k[1], "CLASSIFICATION": k[2], "PAIR_COUNT": int(v)} for k, v in grouped.items()]
    overlap_summary_df = pd.DataFrame(overlap_summary_rows, columns=OVERLAP_SUMMARY_COLUMNS)

    quality_df.to_csv(OUTPUT_DIR / f"{SYMBOL}_zone_quality_report.csv", index=False)
    summary_df.to_csv(OUTPUT_DIR / f"{SYMBOL}_zone_validation_summary.csv", index=False)
    overlap_df.to_csv(OUTPUT_DIR / f"{SYMBOL}_zone_overlap_report.csv", index=False)
    overlap_summary_df.to_csv(OUTPUT_DIR / f"{SYMBOL}_zone_overlap_summary.csv", index=False)

    print("\n" + "=" * 72)
    print("VALIDATION SUMMARY")
    print("=" * 72)
    print(summary_df.to_string(index=False))
    print(f"\nTotal overlap pairs: {len(overlap_df)}")
    if not overlap_df.empty:
        print(overlap_df["CLASSIFICATION"].value_counts().to_string())
    print(f"\nReports saved to: {OUTPUT_DIR}")
    print("Input swing-point and zone CSV files were not modified.")
    return 0 if not summary_df.empty and (summary_df["STATUS"] == "PASS").all() else 1


if __name__ == "__main__":
    raise SystemExit(main())
