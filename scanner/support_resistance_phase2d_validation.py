"""
StockScanner - Support & Resistance Phase 2D: Zone Quality Validation

Read-only validation of generated support/resistance zones.
The script never modifies swing-point or zone input CSV files.

Expected input files:
  <base-dir>/<SYMBOL>_<timeframe>_swing_points.csv
  <base-dir>/zones/<SYMBOL>_<timeframe>_zones.csv

Default base directory:
  C:\\StockScanner\\data\\support_resistance

Outputs:
  <base-dir>/validation/<SYMBOL>_zone_quality_report.csv
  <base-dir>/validation/<SYMBOL>_zone_quality_summary.csv
  <base-dir>/validation/<SYMBOL>_zone_quality_warnings.csv
  <base-dir>/validation/<SYMBOL>_zone_quality_errors.csv

Example:
  python .\\scanner\\support_resistance_phase2d_validation.py
  python .\\scanner\\support_resistance_phase2d_validation.py --symbol AAPL --min-width-pct 0.05 --max-width-pct 2.0 --min-touch-count 2

Width thresholds are optional. If omitted, width is measured and reported but
not classified as unusually narrow/wide. The touch-count threshold defaults
to 2 and can be changed with --min-touch-count.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

import pandas as pd


DEFAULT_BASE_DIR = Path(r"C:\StockScanner\data\support_resistance")
DEFAULT_TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]

ZONE_REQUIRED = {
    "SYMBOL", "TIMEFRAME", "ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER",
    "ZONE_MID", "TOUCH_COUNT", "FIRST_TOUCH", "LAST_TOUCH", "STRENGTH",
}
SWING_REQUIRED = {
    "timestamp", "high", "low", "SWING_HIGH", "SWING_LOW",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only Phase 2D support/resistance zone quality validation."
    )
    parser.add_argument("--symbol", default="AAPL", help="Stock symbol (default: AAPL)")
    parser.add_argument(
        "--base-dir", type=Path, default=DEFAULT_BASE_DIR,
        help="Support/resistance data directory."
    )
    parser.add_argument(
        "--timeframes", nargs="+", default=DEFAULT_TIMEFRAMES,
        help="Timeframes to validate."
    )
    parser.add_argument(
        "--min-width-pct", type=float, default=None,
        help="Optional minimum acceptable zone width percentage; narrower zones warn."
    )
    parser.add_argument(
        "--max-width-pct", type=float, default=None,
        help="Optional maximum acceptable zone width percentage; wider zones warn."
    )
    parser.add_argument(
        "--min-touch-count", type=int, default=2,
        help="Warn when TOUCH_COUNT is below this value (default: 2)."
    )
    return parser.parse_args()


def as_bool(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series
    normalized = series.astype(str).str.strip().str.lower()
    return normalized.isin({"true", "1", "yes", "y"})


def add_issue(
    issues: list[dict[str, Any]],
    *,
    severity: str,
    symbol: str,
    timeframe: str,
    zone_row: Any,
    issue_code: str,
    message: str,
) -> None:
    issues.append({
        "SYMBOL": symbol,
        "TIMEFRAME": timeframe,
        "ZONE_CSV_ROW": zone_row,
        "SEVERITY": severity,
        "ISSUE_CODE": issue_code,
        "MESSAGE": message,
    })


def validate_timeframe(
    symbol: str,
    timeframe: str,
    base_dir: Path,
    min_width_pct: float | None,
    max_width_pct: float | None,
    min_touch_count: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    zone_path = base_dir / "zones" / f"{symbol}_{timeframe}_zones.csv"
    swing_path = base_dir / f"{symbol}_{timeframe}_swing_points.csv"

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []

    if not zone_path.exists():
        add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                  zone_row="", issue_code="MISSING_ZONE_FILE",
                  message=f"Zone CSV not found: {zone_path}")
        return rows, warnings, errors, {
            "SYMBOL": symbol, "TIMEFRAME": timeframe, "STATUS": "FAILED",
            "ZONE_COUNT": 0, "VALID_ZONES": 0, "INVALID_ZONES": 0,
            "ERROR_COUNT": len(errors), "WARNING_COUNT": 0,
        }

    if not swing_path.exists():
        add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                  zone_row="", issue_code="MISSING_SWING_FILE",
                  message=f"Swing-point CSV not found: {swing_path}")
        return rows, warnings, errors, {
            "SYMBOL": symbol, "TIMEFRAME": timeframe, "STATUS": "FAILED",
            "ZONE_COUNT": 0, "VALID_ZONES": 0, "INVALID_ZONES": 0,
            "ERROR_COUNT": len(errors), "WARNING_COUNT": 0,
        }

    try:
        zones = pd.read_csv(zone_path)
        swings = pd.read_csv(swing_path)
    except Exception as exc:
        add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                  zone_row="", issue_code="CSV_READ_ERROR", message=str(exc))
        return rows, warnings, errors, {
            "SYMBOL": symbol, "TIMEFRAME": timeframe, "STATUS": "FAILED",
            "ZONE_COUNT": 0, "VALID_ZONES": 0, "INVALID_ZONES": 0,
            "ERROR_COUNT": len(errors), "WARNING_COUNT": 0,
        }

    missing_zone = sorted(ZONE_REQUIRED - set(zones.columns))
    missing_swing = sorted(SWING_REQUIRED - set(swings.columns))
    if missing_zone:
        add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                  zone_row="", issue_code="MISSING_ZONE_COLUMNS",
                  message="Missing columns: " + ", ".join(missing_zone))
    if missing_swing:
        add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                  zone_row="", issue_code="MISSING_SWING_COLUMNS",
                  message="Missing columns: " + ", ".join(missing_swing))
    if missing_zone or missing_swing:
        return rows, warnings, errors, {
            "SYMBOL": symbol, "TIMEFRAME": timeframe, "STATUS": "FAILED",
            "ZONE_COUNT": len(zones), "VALID_ZONES": 0, "INVALID_ZONES": len(zones),
            "ERROR_COUNT": len(errors), "WARNING_COUNT": 0,
        }

    # STRENGTH is categorical in the existing zone generator ("Weak",
    # "Moderate", "Strong"), not a numeric field. Preserve its text value.
    for col in ["ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "TOUCH_COUNT"]:
        zones[col] = pd.to_numeric(zones[col], errors="coerce")
    swings["high"] = pd.to_numeric(swings["high"], errors="coerce")
    swings["low"] = pd.to_numeric(swings["low"], errors="coerce")
    swing_high_flags = as_bool(swings["SWING_HIGH"])
    swing_low_flags = as_bool(swings["SWING_LOW"])

    valid_count = 0
    width_values: list[float] = []
    touch_values: list[float] = []
    strength_counts = {"WEAK": 0, "MODERATE": 0, "STRONG": 0}
    mismatch_count = 0

    for idx, zone in zones.iterrows():
        csv_row = int(idx) + 2
        zone_type = str(zone["ZONE_TYPE"]).strip().upper()
        if str(zone["SYMBOL"]).strip().upper() != symbol:
            add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                      zone_row=csv_row, issue_code="SYMBOL_MISMATCH",
                      message=f"Zone SYMBOL is {zone['SYMBOL']!r}, expected {symbol!r}.")
        if str(zone["TIMEFRAME"]).strip() != timeframe:
            add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                      zone_row=csv_row, issue_code="TIMEFRAME_MISMATCH",
                      message=f"Zone TIMEFRAME is {zone['TIMEFRAME']!r}, expected {timeframe!r}.")
        lower = zone["ZONE_LOWER"]
        upper = zone["ZONE_UPPER"]
        mid = zone["ZONE_MID"]
        touch_count = zone["TOUCH_COUNT"]
        strength_raw = zone["STRENGTH"]
        strength = str(strength_raw).strip().upper() if pd.notna(strength_raw) else ""
        zone_errors_before = len(errors)

        if zone_type not in {"SUPPORT", "RESISTANCE"}:
            add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                      zone_row=csv_row, issue_code="INVALID_ZONE_TYPE",
                      message=f"ZONE_TYPE must be SUPPORT or RESISTANCE; found {zone_type!r}.")
        for field, value in [
            ("ZONE_LOWER", lower), ("ZONE_UPPER", upper),
            ("ZONE_MID", mid), ("TOUCH_COUNT", touch_count)
        ]:
            if pd.isna(value) or not math.isfinite(float(value)):
                add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                          zone_row=csv_row, issue_code=f"INVALID_{field}",
                          message=f"{field} is missing or not a finite number.")

        numeric_ok = all(pd.notna(v) and math.isfinite(float(v))
                         for v in [lower, upper, mid, touch_count])
        width_pct = float("nan")
        contained_swings = 0
        if numeric_ok:
            if lower >= upper:
                add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                          zone_row=csv_row, issue_code="INVALID_ZONE_BOUNDS",
                          message="ZONE_LOWER must be less than ZONE_UPPER.")
            if not (lower <= mid <= upper):
                add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                          zone_row=csv_row, issue_code="MIDPOINT_OUTSIDE_ZONE",
                          message="ZONE_MID must be between ZONE_LOWER and ZONE_UPPER.")
            if touch_count < 0:
                add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                          zone_row=csv_row, issue_code="NEGATIVE_TOUCH_COUNT",
                          message="TOUCH_COUNT cannot be negative.")
            if strength not in {"WEAK", "MODERATE", "STRONG"}:
                add_issue(errors, severity="ERROR", symbol=symbol, timeframe=timeframe,
                          zone_row=csv_row, issue_code="INVALID_STRENGTH",
                          message=f"STRENGTH must be Weak, Moderate, or Strong; found {strength_raw!r}.")
            else:
                strength_counts[strength] += 1
                expected_strength = (
                    "STRONG" if touch_count >= 5
                    else "MODERATE" if touch_count >= 3
                    else "WEAK"
                )
                if strength != expected_strength:
                    add_issue(warnings, severity="WARNING", symbol=symbol, timeframe=timeframe,
                              zone_row=csv_row, issue_code="STRENGTH_TOUCH_MISMATCH",
                              message=(f"STRENGTH is {strength_raw!r}, but TOUCH_COUNT={touch_count:g}; "
                                       f"the generator's rule would classify it as {expected_strength.title()}." ))
            if mid > 0 and upper >= lower:
                width_pct = (upper - lower) / mid * 100.0
                width_values.append(width_pct)
                if min_width_pct is not None and width_pct < min_width_pct:
                    add_issue(warnings, severity="WARNING", symbol=symbol, timeframe=timeframe,
                              zone_row=csv_row, issue_code="ZONE_TOO_NARROW",
                              message=f"Width {width_pct:.6f}% is below configured minimum {min_width_pct:.6f}%.")
                if max_width_pct is not None and width_pct > max_width_pct:
                    add_issue(warnings, severity="WARNING", symbol=symbol, timeframe=timeframe,
                              zone_row=csv_row, issue_code="ZONE_TOO_WIDE",
                              message=f"Width {width_pct:.6f}% exceeds configured maximum {max_width_pct:.6f}%.")

            if touch_count < min_touch_count:
                add_issue(warnings, severity="WARNING", symbol=symbol, timeframe=timeframe,
                          zone_row=csv_row, issue_code="LOW_TOUCH_COUNT",
                          message=f"TOUCH_COUNT {touch_count:g} is below configured minimum {min_touch_count}.")

            touch_values.append(float(touch_count))

            # Count same-timeframe swing points of the matching type inside the zone.
            if upper >= lower and zone_type in {"SUPPORT", "RESISTANCE"}:
                if zone_type == "RESISTANCE":
                    mask = swing_high_flags & swings["high"].between(lower, upper, inclusive="both")
                else:
                    mask = swing_low_flags & swings["low"].between(lower, upper, inclusive="both")
                contained_swings = int(mask.sum())
                if contained_swings != int(touch_count):
                    mismatch_count += 1
                    add_issue(warnings, severity="WARNING", symbol=symbol, timeframe=timeframe,
                              zone_row=csv_row, issue_code="TOUCH_COUNT_SWING_MISMATCH",
                              message=(f"Recorded TOUCH_COUNT={touch_count:g}; matching swing points "
                                       f"inside zone={contained_swings}. Overlapping zones can affect this comparison."))

        if len(errors) == zone_errors_before:
            valid_count += 1

        rows.append({
            "SYMBOL": str(zone["SYMBOL"]),
            "TIMEFRAME": str(zone["TIMEFRAME"]),
            "ZONE_CSV_ROW": csv_row,
            "ZONE_TYPE": zone_type,
            "ZONE_LOWER": lower,
            "ZONE_UPPER": upper,
            "ZONE_MID": mid,
            "ZONE_WIDTH": (upper - lower) if numeric_ok else float("nan"),
            "ZONE_WIDTH_PCT": width_pct,
            "TOUCH_COUNT": touch_count,
            "MATCHING_SWING_POINTS_IN_ZONE": contained_swings,
            "TOUCH_COUNT_MATCH": (
                bool(contained_swings == int(touch_count)) if numeric_ok else False
            ),
            "STRENGTH": strength_raw,
            "FIRST_TOUCH": zone["FIRST_TOUCH"],
            "LAST_TOUCH": zone["LAST_TOUCH"],
            "ZONE_VALID": len(errors) == zone_errors_before,
        })

    status = "PASSED" if not errors else "FAILED"
    summary = {
        "SYMBOL": symbol,
        "TIMEFRAME": timeframe,
        "STATUS": status,
        "ZONE_COUNT": len(zones),
        "VALID_ZONES": valid_count,
        "INVALID_ZONES": len(zones) - valid_count,
        "ERROR_COUNT": len(errors),
        "WARNING_COUNT": len(warnings),
        "AVERAGE_WIDTH_PCT": (
            sum(width_values) / len(width_values) if width_values else float("nan")
        ),
        "MIN_WIDTH_PCT": min(width_values) if width_values else float("nan"),
        "MAX_WIDTH_PCT": max(width_values) if width_values else float("nan"),
        "AVERAGE_TOUCH_COUNT": (
            sum(touch_values) / len(touch_values) if touch_values else float("nan")
        ),
        "WEAK_ZONES": strength_counts["WEAK"],
        "MODERATE_ZONES": strength_counts["MODERATE"],
        "STRONG_ZONES": strength_counts["STRONG"],
        "TOUCH_COUNT_MISMATCH_ZONES": mismatch_count,
    }
    return rows, warnings, errors, summary


def main() -> int:
    args = parse_args()
    symbol = args.symbol.upper().strip()

    if args.min_width_pct is not None and args.min_width_pct < 0:
        print("ERROR: --min-width-pct cannot be negative.")
        return 2
    if args.max_width_pct is not None and args.max_width_pct < 0:
        print("ERROR: --max-width-pct cannot be negative.")
        return 2
    if (args.min_width_pct is not None and args.max_width_pct is not None
            and args.min_width_pct > args.max_width_pct):
        print("ERROR: --min-width-pct cannot exceed --max-width-pct.")
        return 2
    if args.min_touch_count < 0:
        print("ERROR: --min-touch-count cannot be negative.")
        return 2

    all_rows: list[dict[str, Any]] = []
    all_warnings: list[dict[str, Any]] = []
    all_errors: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    processed = 0

    print("=" * 68)
    print("SUPPORT & RESISTANCE - PHASE 2D ZONE QUALITY VALIDATION")
    print("=" * 68)
    print(f"Symbol       : {symbol}")
    print(f"Data folder  : {args.base_dir}")
    print("Input mode   : READ ONLY (swing and zone CSVs are never modified)")
    print(f"Width limits : {args.min_width_pct if args.min_width_pct is not None else 'Not configured'}"
          f" to {args.max_width_pct if args.max_width_pct is not None else 'Not configured'} %")
    print(f"Min touches  : {args.min_touch_count}")

    for timeframe in args.timeframes:
        result = validate_timeframe(
            symbol, timeframe, args.base_dir,
            args.min_width_pct, args.max_width_pct, args.min_touch_count
        )
        rows, warnings, errors, summary = result
        all_rows.extend(rows)
        all_warnings.extend(warnings)
        all_errors.extend(errors)
        summaries.append(summary)
        if summary.get("STATUS") != "FAILED":
            processed += 1
        print(
            f"{timeframe:>3} | Zones {summary.get('ZONE_COUNT', 0)}"
            f" | Valid {summary.get('VALID_ZONES', 0)}"
            f" | Errors {summary.get('ERROR_COUNT', 0)}"
            f" | Warnings {summary.get('WARNING_COUNT', 0)}"
        )

    output_dir = args.base_dir / "validation"
    output_dir.mkdir(parents=True, exist_ok=True)

    report_path = output_dir / f"{symbol}_zone_quality_report.csv"
    summary_path = output_dir / f"{symbol}_zone_quality_summary.csv"
    warning_path = output_dir / f"{symbol}_zone_quality_warnings.csv"
    error_path = output_dir / f"{symbol}_zone_quality_errors.csv"

    pd.DataFrame(all_rows).to_csv(report_path, index=False)
    pd.DataFrame(summaries).to_csv(summary_path, index=False)
    pd.DataFrame(all_warnings).to_csv(warning_path, index=False)
    pd.DataFrame(all_errors).to_csv(error_path, index=False)

    total_zones = sum(int(s.get("ZONE_COUNT", 0)) for s in summaries)
    valid_zones = sum(int(s.get("VALID_ZONES", 0)) for s in summaries)
    total_warnings = len(all_warnings)
    total_errors = len(all_errors)

    print("\n" + "=" * 68)
    print("PHASE 2D SUMMARY")
    print("=" * 68)
    print(f"Timeframes processed : {processed}/{len(args.timeframes)}")
    print(f"Total zones          : {total_zones}")
    print(f"Structurally valid   : {valid_zones}")
    print(f"Warnings             : {total_warnings}")
    print(f"Errors               : {total_errors}")
    print(f"Saved                : {report_path}")
    print(f"Saved                : {summary_path}")
    print(f"Saved                : {warning_path}")
    print(f"Saved                : {error_path}")
    print("\nReview the reports before approving Phase 2D.")

    if processed != len(args.timeframes) or total_errors > 0:
        print("RESULT: Phase 2D validation needs review; one or more errors/timeframes failed.")
        return 1
    print("RESULT: Script completed. This is not automatic approval of zone quality.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
