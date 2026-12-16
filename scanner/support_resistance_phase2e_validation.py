"""
SUPPORT & RESISTANCE - PHASE 2E
Historical price interaction validation.

READ-ONLY INPUTS. All reports are written to a separate validation folder.
This script is intentionally independent of the frozen swing/zone generators.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import math
import pandas as pd

# ---------------------------- DEFAULT CONFIGURATION ----------------------------
DEFAULT_SYMBOL = "AAPL"
DEFAULT_TIMEFRAME = "5m"
DEFAULT_CANDLE_FILE = Path(r"C:\StockScanner\stocks_data\AAPL_5m.csv")
DEFAULT_SWING_FILE = Path(r"C:\StockScanner\data\support_resistance\AAPL_5m_swing_points.csv")
DEFAULT_ZONE_FILE = Path(r"C:\StockScanner\data\support_resistance\zones\AAPL_5m_zones.csv")
DEFAULT_OUTPUT_DIR = Path(r"C:\StockScanner\data\support_resistance\validation\phase2e")

CLUSTER_TOLERANCE = 0.003       # Must match the frozen zone generator (0.30%)
PIVOT_WINDOW = 5                # Existing swing detector confirmation delay
APPROACH_DISTANCE_PCT = 0.001   # 0.10% of zone midpoint
BOUNCE_DISTANCE_PCT = 0.003     # 0.30% of zone midpoint
BREAKOUT_CONSECUTIVE_CLOSES = 2
PRICE_LEVEL_TOLERANCE_PCT = 0.001  # 0.10% of average reaction price

# ---------------------------- BASIC HELPERS ----------------------------

def timestamp_column(df):
    for col in ("TIMESTAMP", "DATETIME", "DATE"):
        if col in df.columns:
            return col
    raise ValueError("No timestamp/datetime/date column found.")

def bool_series(series):
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    if pd.api.types.is_numeric_dtype(series):
        return series.fillna(0).ne(0)
    return series.astype(str).str.strip().str.lower().isin(("true", "1", "yes"))

def load_inputs(candle_path, swing_path, zone_path):
    candles = pd.read_csv(candle_path)
    swings = pd.read_csv(swing_path)
    zones = pd.read_csv(zone_path)
    for frame in (candles, swings, zones):
        frame.columns = [str(c).strip().upper() for c in frame.columns]

    tc = timestamp_column(candles)
    ts = timestamp_column(swings)
    candles["TS"] = pd.to_datetime(candles[tc], utc=True, errors="coerce")
    swings["TS"] = pd.to_datetime(swings[ts], utc=True, errors="coerce")

    for col in ("OPEN", "HIGH", "LOW", "CLOSE"):
        if col not in candles:
            raise ValueError(f"Candle file is missing {col}.")
        candles[col] = pd.to_numeric(candles[col], errors="coerce")
    for col in ("HIGH", "LOW"):
        if col not in swings:
            raise ValueError(f"Swing file is missing {col}.")
        swings[col] = pd.to_numeric(swings[col], errors="coerce")
    for col in ("SWING_HIGH", "SWING_LOW"):
        if col not in swings:
            raise ValueError(f"Swing file is missing {col}.")
    required_zone = ["ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "TOUCH_COUNT"]
    missing = [c for c in required_zone if c not in zones]
    if missing:
        raise ValueError(f"Zone file is missing columns: {missing}")

    candles = candles.dropna(subset=["TS", "OPEN", "HIGH", "LOW", "CLOSE"]).sort_values("TS").reset_index(drop=True)
    swings = swings.dropna(subset=["TS"]).sort_values("TS").reset_index(drop=True)
    for col in ("ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "TOUCH_COUNT"):
        zones[col] = pd.to_numeric(zones[col], errors="coerce")
    zones["ZONE_TYPE"] = zones["ZONE_TYPE"].astype(str).str.upper().str.strip()
    if candles["TS"].duplicated().any() or swings["TS"].duplicated().any():
        raise ValueError("Duplicate timestamps found. Resolve duplicates before Phase 2E.")
    return candles, swings, zones

# ---------------------------- RECONSTRUCT ORIGINAL ZONES ----------------------------

def reconstruct_zones(swings, zone_file, symbol, timeframe, cluster_tolerance):
    """Reproduce the original fixed-anchor clustering; then match output rows."""
    work = swings.copy()
    work["SWING_HIGH"] = bool_series(work["SWING_HIGH"])
    work["SWING_LOW"] = bool_series(work["SWING_LOW"])
    # Map swing candle timestamps to row positions in the complete candle/swing series.
    ts_to_idx = {ts: i for i, ts in enumerate(work["TS"])}
    reconstructed = []

    for zone_type, flag, price_col in (
        ("RESISTANCE", "SWING_HIGH", "HIGH"),
        ("SUPPORT", "SWING_LOW", "LOW"),
    ):
        pts = work.loc[work[flag] & work[price_col].notna(), ["TS", price_col]].copy()
        pts = pts.rename(columns={price_col: "PRICE"}).sort_values("PRICE").reset_index(drop=True)
        clusters, current, anchor = [], [], None
        for row in pts.to_dict("records"):
            price = float(row["PRICE"])
            if anchor is None:
                current, anchor = [row], price
            elif abs(price - anchor) / abs(anchor) <= cluster_tolerance:
                current.append(row)
            else:
                clusters.append(current)
                current, anchor = [row], price
        if current:
            clusters.append(current)

        for cluster in clusters:
            prices = [float(x["PRICE"]) for x in cluster]
            mid = sum(prices) / len(prices)
            padding = mid * cluster_tolerance / 2
            member_ts = [x["TS"] for x in cluster]
            confirmation_ts = []
            for swing_ts in member_ts:
                idx = ts_to_idx[swing_ts]
                confirm_idx = idx + PIVOT_WINDOW
                if confirm_idx >= len(work):
                    raise ValueError(
                        f"Swing at {swing_ts} has fewer than {PIVOT_WINDOW} later candles; "
                        "its confirmation time cannot be established."
                    )
                confirmation_ts.append(work.iloc[confirm_idx]["TS"])
            reconstructed.append({
                "ZONE_TYPE": zone_type,
                "ZONE_LOWER_REBUILT": min(prices) - padding,
                "ZONE_UPPER_REBUILT": max(prices) + padding,
                "ZONE_MID_REBUILT": mid,
                "TOUCH_COUNT_REBUILT": len(cluster),
                "FIRST_TOUCH_REBUILT": min(member_ts),
                "LAST_TOUCH_REBUILT": max(member_ts),
                "ZONE_AVAILABLE_TIME": max(confirmation_ts),
                "CONSTITUENT_SWING_TIMES": "|".join(str(x) for x in sorted(member_ts)),
            })

    rebuilt = pd.DataFrame(reconstructed)
    # Match using all fields that identify the generator's cluster. Price fields
    # were rounded to 4 decimals in the original output.
    matched_rows = []
    used = set()
    for zidx, z in zone_file.reset_index(drop=True).iterrows():
        candidates = rebuilt[
            (rebuilt["ZONE_TYPE"] == z["ZONE_TYPE"])
            & (rebuilt["TOUCH_COUNT_REBUILT"] == int(z["TOUCH_COUNT"]))
            & (rebuilt["FIRST_TOUCH_REBUILT"] == pd.to_datetime(z["FIRST_TOUCH"], utc=True))
            & (rebuilt["LAST_TOUCH_REBUILT"] == pd.to_datetime(z["LAST_TOUCH"], utc=True))
            & ((rebuilt["ZONE_MID_REBUILT"] - z["ZONE_MID"]).abs() <= 0.000051)
            & ((rebuilt["ZONE_LOWER_REBUILT"] - z["ZONE_LOWER"]).abs() <= 0.000051)
            & ((rebuilt["ZONE_UPPER_REBUILT"] - z["ZONE_UPPER"]).abs() <= 0.000051)
        ]
        candidates = candidates.loc[~candidates.index.isin(used)]
        if len(candidates) != 1:
            matched_rows.append({
                "ZONE_ID": f"{symbol}_{timeframe}_{z['ZONE_TYPE']}_{zidx+1:03d}",
                "ZONE_TYPE": z["ZONE_TYPE"],
                "MATCH_STATUS": "NO_UNIQUE_RECONSTRUCTION",
                "ZONE_AVAILABLE_TIME": pd.NaT,
                "CONSTITUENT_SWING_COUNT": int(z["TOUCH_COUNT"]),
                "CONSTITUENT_SWING_TIMES": "",
            })
            continue
        ridx = candidates.index[0]
        used.add(ridx)
        r = candidates.iloc[0]
        matched_rows.append({
            "ZONE_ID": f"{symbol}_{timeframe}_{z['ZONE_TYPE']}_{zidx+1:03d}",
            "ZONE_TYPE": z["ZONE_TYPE"],
            "MATCH_STATUS": "MATCHED",
            "ZONE_AVAILABLE_TIME": r["ZONE_AVAILABLE_TIME"],
            "CONSTITUENT_SWING_COUNT": int(r["TOUCH_COUNT_REBUILT"]),
            "CONSTITUENT_SWING_TIMES": r["CONSTITUENT_SWING_TIMES"],
        })
    matched = pd.DataFrame(matched_rows)
    out = zone_file.reset_index(drop=True).copy()
    out.insert(0, "ZONE_ID", matched["ZONE_ID"])
    out["MATCH_STATUS"] = matched["MATCH_STATUS"]
    out["ZONE_AVAILABLE_TIME"] = matched["ZONE_AVAILABLE_TIME"]
    out["CONSTITUENT_SWING_COUNT"] = matched["CONSTITUENT_SWING_COUNT"]
    out["CONSTITUENT_SWING_TIMES"] = matched["CONSTITUENT_SWING_TIMES"]
    return out

# ---------------------------- EVENT DETECTION ----------------------------

def zone_overlap_map(zones):
    result = {}
    for i, z in zones.iterrows():
        peers = []
        for j, other in zones.iterrows():
            if i == j:
                continue
            if max(z["ZONE_LOWER"], other["ZONE_LOWER"]) <= min(z["ZONE_UPPER"], other["ZONE_UPPER"]):
                peers.append(str(other["ZONE_ID"]))
        result[str(z["ZONE_ID"])] = peers
    return result

def detect_approaches(candles, zone, approach_pct):
    lower, upper, mid = float(zone["ZONE_LOWER"]), float(zone["ZONE_UPPER"]), float(zone["ZONE_MID"])
    dist = mid * approach_pct
    is_support = zone["ZONE_TYPE"] == "SUPPORT"
    active = False
    start = None
    records = []
    for i, c in candles.iterrows():
        inside = c["HIGH"] >= lower and c["LOW"] <= upper
        near = (c["LOW"] > upper and c["LOW"] <= upper + dist) if is_support else (c["HIGH"] < lower and c["HIGH"] >= lower - dist)
        if near and not inside:
            if not active:
                start = i
                active = True
        elif active:
            records.append({"APPROACH_START": candles.iloc[start]["TS"], "APPROACH_END": candles.iloc[i-1]["TS"]})
            active, start = False, None
    if active:
        records.append({"APPROACH_START": candles.iloc[start]["TS"], "APPROACH_END": candles.iloc[len(candles)-1]["TS"]})
    return records

def detect_visits(candles, zone, bounce_pct, breakout_closes):
    lower, upper, mid = map(float, (zone["ZONE_LOWER"], zone["ZONE_UPPER"], zone["ZONE_MID"]))
    support = zone["ZONE_TYPE"] == "SUPPORT"
    inside = ((candles["HIGH"] >= lower) & (candles["LOW"] <= upper)).to_numpy()
    starts = [i for i, v in enumerate(inside) if v and (i == 0 or not inside[i-1])]
    ends = []
    for s in starts:
        e = s
        while e + 1 < len(inside) and inside[e+1]:
            e += 1
        ends.append((s, e))

    records = []
    for visit_no, (s, e) in enumerate(ends, 1):
        next_start = ends[visit_no][0] if visit_no < len(ends) else len(candles)
        # Reaction price is the extreme of candles that actually intersected the zone.
        in_zone = candles.iloc[s:e+1]
        reaction_price = float(in_zone["LOW"].min() if support else in_zone["HIGH"].max())
        bounce_target = mid * (1 + bounce_pct) if support else mid * (1 - bounce_pct)
        breakout_side = "BELOW" if support else "ABOVE"
        bounce_idx = breakout_idx = None
        breakout_count = 0
        for j in range(s, next_start):
            c = candles.iloc[j]
            beyond = c["CLOSE"] < lower if support else c["CLOSE"] > upper
            breakout_count = breakout_count + 1 if beyond else 0
            if breakout_count >= breakout_closes and breakout_idx is None:
                breakout_idx = j
            bounce_hit = c["HIGH"] >= bounce_target if support else c["LOW"] <= bounce_target
            if bounce_hit and bounce_idx is None:
                bounce_idx = j
            if bounce_idx is not None or breakout_idx is not None:
                # OHLC cannot tell which extreme occurred first within one candle.
                break

        if bounce_idx is not None and breakout_idx is not None and bounce_idx == breakout_idx:
            outcome = "AMBIGUOUS"
            outcome_time = candles.iloc[bounce_idx]["TS"]
        elif bounce_idx is not None and (breakout_idx is None or bounce_idx < breakout_idx):
            outcome, outcome_time = "BOUNCE", candles.iloc[bounce_idx]["TS"]
        elif breakout_idx is not None:
            outcome, outcome_time = "BREAKOUT", candles.iloc[breakout_idx]["TS"]
        else:
            outcome, outcome_time = "UNRESOLVED", pd.NaT

        records.append({
            "VISIT_NUMBER": visit_no,
            "VISIT_START": candles.iloc[s]["TS"],
            "VISIT_END": candles.iloc[e]["TS"],
            "ZONE_ENTRY_CANDLE_COUNT": e - s + 1,
            "TOUCH_PRICE": round(reaction_price, 6),
            "TOUCH_PRICE_DEVIATION_PCT": round(abs(reaction_price - mid) / mid * 100, 6),
            "OUTCOME": outcome,
            "OUTCOME_TIME": outcome_time,
            "BREAKOUT_SIDE": breakout_side if outcome == "BREAKOUT" else "",
            "BOUNCE_TARGET": round(bounce_target, 6),
            "_BREAKOUT_INDEX": breakout_idx if outcome == "BREAKOUT" else None,
            "_NEXT_VISIT_START": next_start,
        })
    return records

def detect_retests(candles, zone, visits, bounce_pct, breakout_closes):
    lower, upper, mid = map(float, (zone["ZONE_LOWER"], zone["ZONE_UPPER"], zone["ZONE_MID"]))
    support = zone["ZONE_TYPE"] == "SUPPORT"
    rows = []
    for v in visits:
        if v["OUTCOME"] != "BREAKOUT" or v["_BREAKOUT_INDEX"] is None:
            continue
        bidx = int(v["_BREAKOUT_INDEX"])
        target = mid * (1 - bounce_pct) if support else mid * (1 + bounce_pct)
        retest_start = None
        result = "NO_RETEST_OBSERVED"
        result_time = pd.NaT
        for j in range(bidx + 1, len(candles)):
            c = candles.iloc[j]
            touched = c["HIGH"] >= lower and c["LOW"] <= upper
            if retest_start is None and touched:
                retest_start = j
            if retest_start is not None:
                failed = c["CLOSE"] > upper if support else c["CLOSE"] < lower
                # Two consecutive closes back through the broken zone invalidate the retest.
                if j + 1 < len(candles):
                    c2 = candles.iloc[j+1]
                    failed2 = c2["CLOSE"] > upper if support else c2["CLOSE"] < lower
                    if failed and failed2:
                        result, result_time = "FAILED_RETEST", c2["TS"]
                        break
                rejected = c["LOW"] <= target if support else c["HIGH"] >= target
                if j > retest_start and rejected:
                    result, result_time = "SUCCESSFUL_RETEST", c["TS"]
                    break
        rows.append({
            "BREAKOUT_TIME": candles.iloc[bidx]["TS"],
            "RETEST_TIME": candles.iloc[retest_start]["TS"] if retest_start is not None else pd.NaT,
            "RETEST_RESULT": result,
            "RESULT_TIME": result_time,
        })
    return rows

# ---------------------------- REPEATED PRICE TOUCHES ----------------------------

def cluster_reaction_prices(events, tolerance_pct):
    rows = []
    for zone_id, group in events.groupby("ZONE_ID"):
        pts = sorted(group["TOUCH_PRICE"].dropna().astype(float).tolist())
        clusters, current = [], []
        for price in pts:
            if not current:
                current = [price]
            else:
                current_average = sum(current) / len(current)
                if abs(price - current_average) / abs(current_average) <= tolerance_pct:
                    current.append(price)
                else:
                    clusters.append(current)
                    current = [price]
        if current:
            clusters.append(current)
        for n, cluster in enumerate(clusters, 1):
            avg = sum(cluster) / len(cluster)
            rows.append({
                "ZONE_ID": zone_id,
                "TOUCH_CLUSTER_ID": f"{zone_id}_TC{n:02d}",
                "TOUCH_CLUSTER_COUNT": len(cluster),
                "AVERAGE_REACTION_PRICE": round(avg, 6),
                "MIN_REACTION_PRICE": round(min(cluster), 6),
                "MAX_REACTION_PRICE": round(max(cluster), 6),
                "PRICE_LEVEL_TOLERANCE_PCT": tolerance_pct * 100,
                "PATTERN": "THREE_OR_MORE_TOUCHES" if len(cluster) >= 3 else ("TWO_TOUCHES" if len(cluster) == 2 else "SINGLE_TOUCH"),
            })
    return pd.DataFrame(rows)

# ---------------------------- CONFIRMED TREND REVERSALS ----------------------------

def detect_reversals(candles, swings, pivot_window):
    sw = swings.copy()
    sw["SWING_HIGH"] = bool_series(sw["SWING_HIGH"])
    sw["SWING_LOW"] = bool_series(sw["SWING_LOW"])
    # A swing at row i becomes usable only at row i + pivot_window.
    candle_index = {ts: i for i, ts in enumerate(candles["TS"])}
    highs, lows = [], []
    for _, r in sw.iterrows():
        if r["TS"] not in candle_index:
            continue
        idx = candle_index[r["TS"]]
        confirm_idx = idx + pivot_window
        if confirm_idx >= len(candles):
            continue
        if r["SWING_HIGH"]:
            highs.append((confirm_idx, idx, float(r["HIGH"]), candles.iloc[confirm_idx]["TS"]))
        if r["SWING_LOW"]:
            lows.append((confirm_idx, idx, float(r["LOW"]), candles.iloc[confirm_idx]["TS"]))
    highs.sort()
    lows.sort()
    events = []
    used_bull = set()
    used_bear = set()
    for i, c in candles.iterrows():
        confirmed_h = [x for x in highs if x[0] <= i]
        confirmed_l = [x for x in lows if x[0] <= i]
        if len(confirmed_h) >= 2 and len(confirmed_l) >= 2:
            h1, h2 = confirmed_h[-2][2], confirmed_h[-1][2]
            l1, l2 = confirmed_l[-2][2], confirmed_l[-1][2]
            latest_h, latest_l = confirmed_h[-1], confirmed_l[-1]
            # Prior bearish structure: lower highs and lower lows.
            if h2 < h1 and l2 < l1 and c["CLOSE"] > latest_h[2] and latest_h[1] not in used_bull:
                events.append({
                    "REVERSAL_TYPE": "BULLISH",
                    "PRIOR_STRUCTURE": "LOWER_HIGHS_LOWER_LOWS",
                    "BREAK_LEVEL": latest_h[2],
                    "BREAK_CLOSE": float(c["CLOSE"]),
                    "BREAK_TIME": c["TS"],
                    "REFERENCE_SWING_CONFIRMATION_TIME": latest_h[3],
                    "CONFIRMATION": "ONE_CANDLE_CLOSE",
                })
                used_bull.add(latest_h[1])
            # Prior bullish structure: higher highs and higher lows.
            if h2 > h1 and l2 > l1 and c["CLOSE"] < latest_l[2] and latest_l[1] not in used_bear:
                events.append({
                    "REVERSAL_TYPE": "BEARISH",
                    "PRIOR_STRUCTURE": "HIGHER_HIGHS_HIGHER_LOWS",
                    "BREAK_LEVEL": latest_l[2],
                    "BREAK_CLOSE": float(c["CLOSE"]),
                    "BREAK_TIME": c["TS"],
                    "REFERENCE_SWING_CONFIRMATION_TIME": latest_l[3],
                    "CONFIRMATION": "ONE_CANDLE_CLOSE",
                })
                used_bear.add(latest_l[1])
    return pd.DataFrame(events)

# ---------------------------- MAIN ----------------------------

def run(args):
    candles, swings, zones = load_inputs(args.candles, args.swings, args.zones)
    if len(candles) != len(swings) or not candles["TS"].equals(swings["TS"]):
        raise ValueError("Candle and swing files must have identical ordered timestamps for exact swing confirmation mapping.")

    zones = reconstruct_zones(swings, zones, args.symbol, args.timeframe, args.cluster_tolerance)
    if not (zones["MATCH_STATUS"] == "MATCHED").all():
        bad = zones.loc[zones["MATCH_STATUS"] != "MATCHED", ["ZONE_ID", "ZONE_TYPE", "ZONE_MID", "TOUCH_COUNT"]]
        raise ValueError("Not all zones could be reconstructed uniquely. No interaction analysis was run.\n" + bad.to_string(index=False))

    overlap_map = zone_overlap_map(zones)
    all_visits, all_approaches, all_retests = [], [], []
    for _, zone in zones.iterrows():
        available = zone["ZONE_AVAILABLE_TIME"]
        eligible = candles.loc[candles["TS"] >= available].reset_index(drop=True)
        if eligible.empty:
            continue
        approaches = detect_approaches(eligible, zone, args.approach_pct)
        for n, a in enumerate(approaches, 1):
            all_approaches.append({
                "ZONE_ID": zone["ZONE_ID"], "ZONE_TYPE": zone["ZONE_TYPE"],
                "APPROACH_NUMBER": n, **a,
            })
        visits = detect_visits(eligible, zone, args.bounce_pct, args.breakout_closes)
        for v in visits:
            row = {k: val for k, val in v.items() if not k.startswith("_")}
            row.update({
                "ZONE_ID": zone["ZONE_ID"], "ZONE_TYPE": zone["ZONE_TYPE"],
                "ZONE_AVAILABLE_TIME": available,
                "OVERLAPS_OTHER_ZONES": bool(overlap_map[str(zone["ZONE_ID"])]),
                "OVERLAPPING_ZONE_IDS": "|".join(overlap_map[str(zone["ZONE_ID"])]),
            })
            all_visits.append(row)
        for r in detect_retests(eligible, zone, visits, args.bounce_pct, args.breakout_closes):
            all_retests.append({"ZONE_ID": zone["ZONE_ID"], "ZONE_TYPE": zone["ZONE_TYPE"], **r})

    visits_df = pd.DataFrame(all_visits)
    approaches_df = pd.DataFrame(all_approaches)
    retests_df = pd.DataFrame(all_retests)
    if visits_df.empty:
        visits_df = pd.DataFrame(columns=["ZONE_ID", "ZONE_TYPE", "VISIT_NUMBER", "VISIT_START", "VISIT_END", "TOUCH_PRICE", "OUTCOME"])
    touch_clusters = cluster_reaction_prices(visits_df, args.price_tolerance_pct) if not visits_df.empty else pd.DataFrame()

    reversal_df = detect_reversals(candles, swings, args.pivot_window)
    summary_rows = []
    for _, z in zones.iterrows():
        g = visits_df[visits_df["ZONE_ID"] == z["ZONE_ID"]] if not visits_df.empty else pd.DataFrame()
        n = len(g)
        b = int((g["OUTCOME"] == "BOUNCE").sum()) if n else 0
        br = int((g["OUTCOME"] == "BREAKOUT").sum()) if n else 0
        amb = int((g["OUTCOME"] == "AMBIGUOUS").sum()) if n else 0
        unresolved = int((g["OUTCOME"] == "UNRESOLVED").sum()) if n else 0
        denom = n - amb - unresolved
        tc = touch_clusters[touch_clusters["ZONE_ID"] == z["ZONE_ID"]] if touch_clusters is not None and not touch_clusters.empty else pd.DataFrame()
        ag = approaches_df[approaches_df["ZONE_ID"] == z["ZONE_ID"]] if not approaches_df.empty else pd.DataFrame()
        rg = retests_df[retests_df["ZONE_ID"] == z["ZONE_ID"]] if not retests_df.empty else pd.DataFrame()
        summary_rows.append({
            "ZONE_ID": z["ZONE_ID"], "ZONE_TYPE": z["ZONE_TYPE"],
            "ZONE_AVAILABLE_TIME": z["ZONE_AVAILABLE_TIME"],
            "APPROACH_COUNT": len(ag),
            "ZONE_VISIT_COUNT": n, "BOUNCE_COUNT": b, "BREAKOUT_COUNT": br,
            "RETEST_EVENT_COUNT": int(rg["RETEST_TIME"].notna().sum()) if not rg.empty else 0,
            "SUCCESSFUL_RETEST_COUNT": int((rg["RETEST_RESULT"] == "SUCCESSFUL_RETEST").sum()) if not rg.empty else 0,
            "FAILED_RETEST_COUNT": int((rg["RETEST_RESULT"] == "FAILED_RETEST").sum()) if not rg.empty else 0,
            "AMBIGUOUS_COUNT": amb, "UNRESOLVED_COUNT": unresolved,
            "ELIGIBLE_OUTCOME_COUNT": denom,
            "BOUNCE_RATE_PCT": round(b / denom * 100, 2) if denom else None,
            "BREAKOUT_RATE_PCT": round(br / denom * 100, 2) if denom else None,
            "REPEATED_BOUNCE_COUNT": max(0, b - 1),
            "TOUCH_CLUSTER_COUNT": len(tc),
            "TWO_TOUCH_PATTERN_COUNT": int((tc["TOUCH_CLUSTER_COUNT"] == 2).sum()) if not tc.empty else 0,
            "THREE_PLUS_TOUCH_PATTERN_COUNT": int((tc["TOUCH_CLUSTER_COUNT"] >= 3).sum()) if not tc.empty else 0,
            "OVERLAPPING_ZONE_COUNT": len(overlap_map[str(z["ZONE_ID"])]),
        })
    summary = pd.DataFrame(summary_rows)

    outdir = args.output_dir
    outdir.mkdir(parents=True, exist_ok=True)
    prefix = f"{args.symbol}_{args.timeframe}"
    outputs = {
        f"{prefix}_phase2e_zone_reconstruction.csv": zones,
        f"{prefix}_phase2e_zone_interactions.csv": visits_df,
        f"{prefix}_phase2e_approaches.csv": approaches_df,
        f"{prefix}_phase2e_retests.csv": retests_df,
        f"{prefix}_phase2e_price_touch_clusters.csv": touch_clusters,
        f"{prefix}_phase2e_trend_reversals.csv": reversal_df,
        f"{prefix}_phase2e_summary.csv": summary,
    }
    for filename, frame in outputs.items():
        frame.to_csv(outdir / filename, index=False)

    print("=" * 68)
    print(f"SUPPORT & RESISTANCE - PHASE 2E | {args.symbol} {args.timeframe}")
    print("=" * 68)
    print(f"Candles: {len(candles)} | Zones reconstructed: {(zones['MATCH_STATUS'] == 'MATCHED').sum()}/{len(zones)}")
    print(f"Zone visits: {len(visits_df)} | Approaches: {len(approaches_df)} | Retests: {len(retests_df)}")
    print(f"Confirmed trend reversals: {len(reversal_df)}")
    if not visits_df.empty:
        print("\nVisit outcomes:")
        print(visits_df["OUTCOME"].value_counts().to_string())
    print(f"\nReports saved to: {outdir}")
    print("Input files were read only; no original CSV or generator was modified.")

def parse_args():
    p = argparse.ArgumentParser(description="Independent, read-only Phase 2E historical zone interaction validation.")
    p.add_argument("--symbol", default=DEFAULT_SYMBOL)
    p.add_argument("--timeframe", default=DEFAULT_TIMEFRAME)
    p.add_argument("--candles", type=Path, default=DEFAULT_CANDLE_FILE)
    p.add_argument("--swings", type=Path, default=DEFAULT_SWING_FILE)
    p.add_argument("--zones", type=Path, default=DEFAULT_ZONE_FILE)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    p.add_argument("--cluster-tolerance", type=float, default=CLUSTER_TOLERANCE)
    p.add_argument("--pivot-window", type=int, default=PIVOT_WINDOW)
    p.add_argument("--approach-pct", type=float, default=APPROACH_DISTANCE_PCT)
    p.add_argument("--bounce-pct", type=float, default=BOUNCE_DISTANCE_PCT)
    p.add_argument("--breakout-closes", type=int, default=BREAKOUT_CONSECUTIVE_CLOSES)
    p.add_argument("--price-tolerance-pct", type=float, default=PRICE_LEVEL_TOLERANCE_PCT)
    return p.parse_args()

if __name__ == "__main__":
    run(parse_args())
