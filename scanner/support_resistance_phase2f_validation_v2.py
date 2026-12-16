"""
StockScanner - Support/Resistance Phase 2F
Overall Zone Quality / Attention Assessment

Read-only inputs:
  validation/AAPL_swing_coverage_report.csv
  validation/AAPL_zone_quality_report.csv
  validation/AAPL_zone_quality_warnings.csv (optional)
  validation/phase2e_v5/AAPL_5m_phase2e_v5_summary.csv (optional)
  validation/phase2e_v5/AAPL_5m_phase2e_v5_zone_reconstruction.csv (optional)
  validation/phase2e_v5/AAPL_5m_phase2e_v5_retests.csv (optional)

Outputs are written only to:
  validation/phase2f/

No source CSVs or earlier phase scripts are modified.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd

# --------------------------- CONFIGURATION ---------------------------

SYMBOL = "AAPL"
BASE_DIR = Path(r"C:\StockScanner\data\support_resistance")
VALIDATION_DIR = BASE_DIR / "validation"
PHASE2E_V5_DIR = VALIDATION_DIR / "phase2e_v5"
OUTPUT_DIR = VALIDATION_DIR / "phase2f_v2"

# Must remain consistent with the approved Phase 2D width validation.
MIN_ZONE_WIDTH_PCT = 0.05
MAX_ZONE_WIDTH_PCT = 2.00

# Evidence-volume threshold is an explicit research setting, not a score.
MIN_ELIGIBLE_VISITS_FOR_SUFFICIENT_EVIDENCE = 3

TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]

# ------------------------------ HELPERS ------------------------------

def read_csv_required(path: Path, required_columns: set[str]) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Required Phase 2F input not found: {path}")
    df = pd.read_csv(path)
    missing = required_columns - set(df.columns)
    if missing:
        raise ValueError(f"{path.name} is missing required columns: {sorted(missing)}")
    return df


def read_csv_optional(path: Path) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


def truthy(value) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def split_zone_rows(value) -> set[int]:
    if pd.isna(value) or str(value).strip() == "":
        return set()
    result = set()
    for part in str(value).split(";"):
        part = part.strip()
        if part:
            try:
                result.add(int(float(part)))
            except ValueError:
                continue
    return result


def zone_key(row) -> tuple:
    # Bounds are generator-derived and should match exactly across phase reports.
    return (
        str(row["TIMEFRAME"]),
        str(row["ZONE_TYPE"]).upper(),
        round(float(row["ZONE_LOWER"]), 6),
        round(float(row["ZONE_UPPER"]), 6),
        round(float(row["ZONE_MID"]), 6),
    )


def classify_reaction(bounce_count: int, breakout_count: int, eligible_count: int) -> str:
    if eligible_count <= 0:
        return "INSUFFICIENT_DATA"
    if bounce_count > 0 and breakout_count > 0:
        return "MIXED"
    if bounce_count > 0:
        return "BOUNCE"
    if breakout_count > 0:
        return "BREAKOUT"
    return "NO_CONFIRMED_REACTION"


def classify_retest(row) -> str:
    counts = {
        "SUCCESSFUL_RETEST_COUNT": int(row.get("SUCCESSFUL_RETEST_COUNT", 0) or 0),
        "FAILED_RETEST_COUNT": int(row.get("FAILED_RETEST_COUNT", 0) or 0),
        "AMBIGUOUS_RETEST_COUNT": int(row.get("AMBIGUOUS_RETEST_COUNT", 0) or 0),
        "UNRESOLVED_RETEST_COUNT": int(row.get("UNRESOLVED_RETEST_COUNT", 0) or 0),
        "NO_RETEST_OBSERVED_COUNT": int(row.get("NO_RETEST_OBSERVED_COUNT", 0) or 0),
        "NO_FOLLOWUP_DATA_COUNT": int(row.get("NO_FOLLOWUP_DATA_COUNT", 0) or 0),
    }
    active = [name for name, count in counts.items() if count > 0]
    if not active:
        return "NOT_OBSERVED"
    labels = {
        "SUCCESSFUL_RETEST_COUNT": "SUCCESSFUL",
        "FAILED_RETEST_COUNT": "FAILED",
        "AMBIGUOUS_RETEST_COUNT": "AMBIGUOUS",
        "UNRESOLVED_RETEST_COUNT": "UNRESOLVED",
        "NO_RETEST_OBSERVED_COUNT": "NOT_OBSERVED",
        "NO_FOLLOWUP_DATA_COUNT": "NO_FOLLOWUP_DATA",
    }
    distinct = {labels[name] for name in active}
    return next(iter(distinct)) if len(distinct) == 1 else "MIXED"


def overall_attention(row) -> tuple[str, str]:
    """
    Transparent rule hierarchy; no weighted score.

    Low: a confirmed structural/coverage/width deficiency.
    High: all core structural gates pass, evidence volume is sufficient,
          and a positive bounce or successful retest is observed.
    Moderate: structurally acceptable, but evidence/strength/reaction is
              weaker, mixed, or limited.
    Insufficient: historical interaction evidence is unavailable.
    """
    if row["SWING_COVERAGE"] == "INCOMPLETE":
        return "LOW_ATTENTION", "Swing coverage is incomplete for this zone"
    if row["SWING_COVERAGE"] != "COMPLETE":
        return "INSUFFICIENT_EVIDENCE", "No complete zone-to-swing coverage mapping is available"
    if row["STRUCTURAL_QUALITY"] == "INVALID":
        return "LOW_ATTENTION", "Phase 2D marks the zone structurally invalid"
    if row["ZONE_WIDTH"] == "OUTSIDE_RANGE":
        return "LOW_ATTENTION", "Zone width is outside the approved Phase 2D range"

    if row["HISTORICAL_REACTION"] == "INSUFFICIENT_DATA":
        return "INSUFFICIENT_EVIDENCE", "No Phase 2E V5 interaction evidence for this timeframe/zone"

    positive_reaction = (
        row["HISTORICAL_REACTION"] in {"BOUNCE", "MIXED"}
        or row["RETEST_BEHAVIOR"] in {"SUCCESSFUL", "MIXED"}
    )
    # Phase 2D warnings do not automatically mean a zone is invalid.
    # ZONE_VALID=True zones with warnings remain structurally valid; the
    # warning count stays visible in the detail report. This is important
    # for informational TOUCH_COUNT_SWING_MISMATCH warnings caused by
    # overlapping zones.
    core_pass = (
        row["SWING_COVERAGE"] == "COMPLETE"
        and row["STRUCTURAL_QUALITY"] != "INVALID"
        and row["ZONE_WIDTH"] == "WITHIN_RANGE"
    )
    if (
        core_pass
        and positive_reaction
        and row["EVIDENCE_VOLUME"] == "SUFFICIENT"
        and row["ZONE_STRENGTH"] in {"MODERATE", "STRONG"}
    ):
        reason = "Core quality checks pass with sufficient positive historical evidence"
        if int(row.get("PHASE2D_WARNING_COUNT", 0) or 0) > 0:
            reason += "; Phase 2D warning(s) remain visible for review"
        return "HIGH_ATTENTION", reason

    return "MODERATE_ATTENTION", "Core quality is acceptable, but strength or historical evidence is limited/mixed"


# -------------------------------- MAIN --------------------------------

def main() -> None:
    coverage = read_csv_required(
        VALIDATION_DIR / f"{SYMBOL}_swing_coverage_report.csv",
        {"SYMBOL", "TIMEFRAME", "COVERED", "MATCHING_ZONE_ROWS"},
    )
    quality = read_csv_required(
        VALIDATION_DIR / f"{SYMBOL}_zone_quality_report.csv",
        {
            "SYMBOL", "TIMEFRAME", "ZONE_CSV_ROW", "ZONE_TYPE",
            "ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "ZONE_WIDTH_PCT",
            "TOUCH_COUNT", "STRENGTH", "ZONE_VALID",
        },
    )
    warnings = read_csv_optional(VALIDATION_DIR / f"{SYMBOL}_zone_quality_warnings.csv")

    # Restrict to the requested symbol; preserve all six timeframes.
    coverage = coverage[coverage["SYMBOL"].astype(str).str.upper() == SYMBOL].copy()
    quality = quality[quality["SYMBOL"].astype(str).str.upper() == SYMBOL].copy()

    if quality.empty:
        raise ValueError(f"No Phase 2D zone-quality rows found for {SYMBOL}")

    # Zone-level Phase 2C coverage is reconstructed from the report's
    # MATCHING_ZONE_ROWS references. A zone with no mapped swing records is
    # explicitly marked NO_MAPPED_SWINGS rather than assumed complete.
    coverage["COVERED_BOOL"] = coverage["COVERED"].map(truthy)
    zone_coverage = {}
    for _, swing in coverage.iterrows():
        for zone_row in split_zone_rows(swing["MATCHING_ZONE_ROWS"]):
            entry = zone_coverage.setdefault(
                (str(swing["TIMEFRAME"]), zone_row),
                {"mapped": 0, "covered": 0, "uncovered": 0},
            )
            entry["mapped"] += 1
            if truthy(swing["COVERED"]):
                entry["covered"] += 1
            else:
                entry["uncovered"] += 1

    # Phase 2D warnings are associated to a specific zone CSV row.
    warning_counts = {}
    if not warnings.empty and {"TIMEFRAME", "ZONE_CSV_ROW"}.issubset(warnings.columns):
        for (tf, zone_row), group in warnings.groupby(["TIMEFRAME", "ZONE_CSV_ROW"]):
            warning_counts[(str(tf), int(zone_row))] = len(group)

    # Load the frozen Phase 2E V5 data. Only 5m is expected in this dataset.
    e_summary = read_csv_optional(PHASE2E_V5_DIR / f"{SYMBOL}_5m_phase2e_v5_summary.csv")
    e_reconstruction = read_csv_optional(
        PHASE2E_V5_DIR / f"{SYMBOL}_5m_phase2e_v5_zone_reconstruction.csv"
    )
    e_retests = read_csv_optional(PHASE2E_V5_DIR / f"{SYMBOL}_5m_phase2e_v5_retests.csv")

    v5_by_zone = {}
    if not e_summary.empty and not e_reconstruction.empty:
        required_recon = {
            "ZONE_ID", "TIMEFRAME", "ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER", "ZONE_MID"
        }
        if not required_recon.issubset(e_reconstruction.columns):
            raise ValueError("Phase 2E V5 zone reconstruction has unexpected columns")
        if "ZONE_ID" not in e_summary.columns:
            raise ValueError("Phase 2E V5 summary is missing ZONE_ID")
        recon_by_key = {}
        for _, rr in e_reconstruction.iterrows():
            recon_by_key[zone_key(rr)] = str(rr["ZONE_ID"])
        summary_by_id = e_summary.set_index("ZONE_ID", drop=False)
        for _, rr in e_reconstruction.iterrows():
            zid = str(rr["ZONE_ID"])
            if zid in summary_by_id.index:
                v5_by_zone[zone_key(rr)] = summary_by_id.loc[zid].to_dict()

    # Add retest detail if summary data is absent or incomplete; V5 summary
    # remains the primary source for its per-zone aggregate counts.
    output_rows = []
    for _, q in quality.iterrows():
        tf = str(q["TIMEFRAME"])
        zone_row = int(q["ZONE_CSV_ROW"])
        key_cov = (tf, zone_row)
        cov = zone_coverage.get(key_cov, {"mapped": 0, "covered": 0, "uncovered": 0})

        if cov["mapped"] == 0:
            coverage_status = "NO_MAPPED_SWINGS"
        elif cov["uncovered"] > 0:
            coverage_status = "INCOMPLETE"
        else:
            coverage_status = "COMPLETE"

        valid = truthy(q["ZONE_VALID"])
        warning_count = warning_counts.get(key_cov, 0)
        structural = "INVALID" if not valid else ("WARNING" if warning_count else "VALID")

        width_pct = float(q["ZONE_WIDTH_PCT"])
        width_status = (
            "WITHIN_RANGE"
            if MIN_ZONE_WIDTH_PCT <= width_pct <= MAX_ZONE_WIDTH_PCT
            else "OUTSIDE_RANGE"
        )

        e = v5_by_zone.get(zone_key(q)) if tf == "5m" else None
        if e is None:
            bounce_count = breakout_count = eligible_count = 0
            reaction = "INSUFFICIENT_DATA"
            retest_behavior = "NOT_OBSERVED"
            evidence_volume = "INSUFFICIENT"
            approach_count = visit_count = ambiguous_visits = unresolved_visits = 0
            success_retests = failed_retests = ambiguous_retests = unresolved_retests = 0
            no_retest = no_followup = 0
            repeated_bounces = 0
            reversal_count = 0
            overlap_group = ""
            overlap_group_size = 0
        else:
            bounce_count = int(e.get("BOUNCE_COUNT", 0) or 0)
            breakout_count = int(e.get("TOTAL_BREAKOUT_COUNT", e.get("BREAKOUT_COUNT", 0)) or 0)
            eligible_count = int(e.get("ELIGIBLE_OUTCOME_COUNT", 0) or 0)
            reaction = classify_reaction(bounce_count, breakout_count, eligible_count)
            retest_behavior = classify_retest(e)
            evidence_volume = (
                "SUFFICIENT"
                if eligible_count >= MIN_ELIGIBLE_VISITS_FOR_SUFFICIENT_EVIDENCE
                else ("LIMITED" if eligible_count > 0 else "INSUFFICIENT")
            )
            approach_count = int(e.get("APPROACH_COUNT", 0) or 0)
            visit_count = int(e.get("ZONE_VISIT_COUNT", 0) or 0)
            ambiguous_visits = int(e.get("AMBIGUOUS_VISIT_COUNT", 0) or 0)
            unresolved_visits = int(e.get("UNRESOLVED_VISIT_COUNT", 0) or 0)
            success_retests = int(e.get("SUCCESSFUL_RETEST_COUNT", 0) or 0)
            failed_retests = int(e.get("FAILED_RETEST_COUNT", 0) or 0)
            ambiguous_retests = int(e.get("AMBIGUOUS_RETEST_COUNT", 0) or 0)
            unresolved_retests = int(e.get("UNRESOLVED_RETEST_COUNT", 0) or 0)
            no_retest = int(e.get("NO_RETEST_OBSERVED_COUNT", 0) or 0)
            no_followup = int(e.get("NO_FOLLOWUP_DATA_COUNT", 0) or 0)
            repeated_bounces = int(e.get("REPEATED_BOUNCE_COUNT", 0) or 0)
            reversal_count = int(e.get("RELATED_REVERSAL_COUNT", 0) or 0)
            overlap_group = str(e.get("OVERLAP_GROUP_ID", "") or "")
            overlap_group_size = int(e.get("OVERLAP_GROUP_SIZE", 0) or 0)

        strength = str(q["STRENGTH"]).strip().upper()
        row = {
            "SYMBOL": SYMBOL,
            "TIMEFRAME": tf,
            "ZONE_CSV_ROW": zone_row,
            "ZONE_ID": (
                str(e.get("ZONE_ID")) if e is not None
                else f"{SYMBOL}_{tf}_{str(q['ZONE_TYPE']).upper()}_ROW_{zone_row}"
            ),
            "ZONE_TYPE": str(q["ZONE_TYPE"]).upper(),
            "ZONE_LOWER": float(q["ZONE_LOWER"]),
            "ZONE_UPPER": float(q["ZONE_UPPER"]),
            "ZONE_MID": float(q["ZONE_MID"]),
            "ZONE_WIDTH_PCT": width_pct,
            "TOUCH_COUNT": int(q["TOUCH_COUNT"]),
            "SWING_COVERAGE": coverage_status,
            "MAPPED_SWING_RECORDS": cov["mapped"],
            "COVERED_SWING_RECORDS": cov["covered"],
            "UNCOVERED_SWING_RECORDS": cov["uncovered"],
            "STRUCTURAL_QUALITY": structural,
            "PHASE2D_WARNING_COUNT": warning_count,
            "ZONE_STRENGTH": strength,
            "ZONE_WIDTH": width_status,
            "HISTORICAL_REACTION": reaction,
            "ZONE_VISIT_COUNT": visit_count,
            "ELIGIBLE_OUTCOME_COUNT": eligible_count,
            "BOUNCE_COUNT": bounce_count,
            "TOTAL_BREAKOUT_COUNT_INCLUDING_GAPS": breakout_count,
            "AMBIGUOUS_VISIT_COUNT": ambiguous_visits,
            "UNRESOLVED_VISIT_COUNT": unresolved_visits,
            "RETEST_BEHAVIOR": retest_behavior,
            "SUCCESSFUL_RETEST_COUNT": success_retests,
            "FAILED_RETEST_COUNT": failed_retests,
            "AMBIGUOUS_RETEST_COUNT": ambiguous_retests,
            "UNRESOLVED_RETEST_COUNT": unresolved_retests,
            "NO_RETEST_OBSERVED_COUNT": no_retest,
            "NO_FOLLOWUP_DATA_COUNT": no_followup,
            "REPEATED_BOUNCE_COUNT": repeated_bounces,
            "RELATED_REVERSAL_COUNT": reversal_count,
            "EVIDENCE_VOLUME": evidence_volume,
            "OVERLAP_GROUP_ID": overlap_group,
            "OVERLAP_GROUP_SIZE": overlap_group_size,
            "ATTENTION_CLASSIFICATION": "",
            "CLASSIFICATION_REASON": "",
        }
        row["ATTENTION_CLASSIFICATION"], row["CLASSIFICATION_REASON"] = overall_attention(row)
        output_rows.append(row)

    result = pd.DataFrame(output_rows)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    detail_path = OUTPUT_DIR / f"{SYMBOL}_phase2f_v2_zone_attention.csv"
    result.to_csv(detail_path, index=False)

    # Summary keeps timeframe and attention class visible; it is not a score.
    summary = (
        result.groupby(["TIMEFRAME", "ATTENTION_CLASSIFICATION"], dropna=False)
        .size().unstack(fill_value=0).reset_index()
    )
    summary_path = OUTPUT_DIR / f"{SYMBOL}_phase2f_v2_attention_summary.csv"
    summary.to_csv(summary_path, index=False)

    component_summary = (
        result.groupby(["TIMEFRAME", "SWING_COVERAGE", "STRUCTURAL_QUALITY",
                        "ZONE_STRENGTH", "ZONE_WIDTH", "HISTORICAL_REACTION",
                        "RETEST_BEHAVIOR", "EVIDENCE_VOLUME"], dropna=False)
        .size().reset_index(name="ZONE_COUNT")
    )
    component_path = OUTPUT_DIR / f"{SYMBOL}_phase2f_v2_component_summary.csv"
    component_summary.to_csv(component_path, index=False)

    print("=" * 68)
    print(f"{SYMBOL} SUPPORT & RESISTANCE - PHASE 2F V2")
    print("=" * 68)
    print(f"Zones assessed       : {len(result)}")
    print(f"Timeframes           : {', '.join(TIMEFRAMES)}")
    print(f"Phase 2E V5 available : {'YES (5m only)' if not e_summary.empty else 'NO'}")
    print("\nAttention classifications:")
    for label in ["HIGH_ATTENTION", "MODERATE_ATTENTION", "LOW_ATTENTION", "INSUFFICIENT_EVIDENCE"]:
        count = int((result["ATTENTION_CLASSIFICATION"] == label).sum())
        print(f"{label.replace('_', ' ').title():24}: {count}")
    print("\nSummary by timeframe:")
    print(summary.to_string(index=False))
    print("\nReports saved:")
    print(detail_path)
    print(summary_path)
    print(component_path)
    print("\nNote: classifications are descriptive attention labels, not predictions.")
    print("Overlapping-zone observations are zone-level and are not independent events.")


if __name__ == "__main__":
    main()
