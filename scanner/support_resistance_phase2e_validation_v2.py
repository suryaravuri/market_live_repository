"""
SUPPORT & RESISTANCE - PHASE 2E VERSION 2
Historical price interaction validation with conservative event sequencing.

READ-ONLY INPUTS. Writes reports only to a separate validation directory.
This script does not modify swing detection, zone generation, or source CSVs.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

# ---------------------------- DEFAULT CONFIGURATION ----------------------------
DEFAULT_SYMBOL = "AAPL"
DEFAULT_TIMEFRAME = "5m"
DEFAULT_CANDLE_FILE = Path(r"C:\StockScanner\stocks_data\AAPL_5m.csv")
DEFAULT_SWING_FILE = Path(r"C:\StockScanner\data\support_resistance\AAPL_5m_swing_points.csv")
DEFAULT_ZONE_FILE = Path(r"C:\StockScanner\data\support_resistance\zones\AAPL_5m_zones.csv")
DEFAULT_OUTPUT_DIR = Path(r"C:\StockScanner\data\support_resistance\validation\phase2e_v2")

CLUSTER_TOLERANCE = 0.003
PIVOT_WINDOW = 5
APPROACH_DISTANCE_PCT = 0.001
BOUNCE_DISTANCE_PCT = 0.003
BREAKOUT_CONSECUTIVE_CLOSES = 2
PRICE_LEVEL_TOLERANCE_PCT = 0.001

# ---------------------------- HELPERS ----------------------------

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

    candles["TS"] = pd.to_datetime(candles[timestamp_column(candles)], utc=True, errors="coerce")
    swings["TS"] = pd.to_datetime(swings[timestamp_column(swings)], utc=True, errors="coerce")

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
    required_zone = ["ZONE_TYPE", "ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "TOUCH_COUNT",
                     "FIRST_TOUCH", "LAST_TOUCH"]
    missing = [c for c in required_zone if c not in zones]
    if missing:
        raise ValueError(f"Zone file is missing columns: {missing}")

    candles = candles.dropna(subset=["TS", "OPEN", "HIGH", "LOW", "CLOSE"]).sort_values("TS").reset_index(drop=True)
    swings = swings.dropna(subset=["TS"]).sort_values("TS").reset_index(drop=True)
    for col in ("ZONE_LOWER", "ZONE_UPPER", "ZONE_MID", "TOUCH_COUNT"):
        zones[col] = pd.to_numeric(zones[col], errors="coerce")
    zones["ZONE_TYPE"] = zones["ZONE_TYPE"].astype(str).str.upper().str.strip()
    if candles["TS"].duplicated().any() or swings["TS"].duplicated().any():
        raise ValueError("Duplicate timestamps found.")
    if candles[["OPEN", "HIGH", "LOW", "CLOSE"]].isna().any().any():
        raise ValueError("Candle OHLC contains invalid numeric values.")
    if len(candles) != len(swings) or not candles["TS"].equals(swings["TS"]):
        raise ValueError("Candle and swing files must have identical ordered timestamps.")
    return candles, swings, zones

# ---------------------------- ZONE RECONSTRUCTION ----------------------------

def reconstruct_zones(swings, zone_file, symbol, timeframe, cluster_tolerance, pivot_window):
    work = swings.copy()
    work["SWING_HIGH"] = bool_series(work["SWING_HIGH"])
    work["SWING_LOW"] = bool_series(work["SWING_LOW"])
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
            confirmation_indices = []
            for swing_ts in member_ts:
                confirm_idx = ts_to_idx[swing_ts] + pivot_window
                if confirm_idx >= len(work):
                    raise ValueError(
                        f"Swing at {swing_ts} has fewer than {pivot_window} later candles; "
                        "confirmation time cannot be established."
                    )
                confirmation_indices.append(confirm_idx)
            last_confirmation_idx = max(confirmation_indices)
            first_eligible_idx = last_confirmation_idx + 1
            reconstructed.append({
                "ZONE_TYPE": zone_type,
                "ZONE_LOWER_REBUILT": min(prices) - padding,
                "ZONE_UPPER_REBUILT": max(prices) + padding,
                "ZONE_MID_REBUILT": mid,
                "TOUCH_COUNT_REBUILT": len(cluster),
                "FIRST_TOUCH_REBUILT": min(member_ts),
                "LAST_TOUCH_REBUILT": max(member_ts),
                "ZONE_AVAILABLE_TIME": work.iloc[last_confirmation_idx]["TS"],
                "ZONE_FIRST_ELIGIBLE_TIME": work.iloc[first_eligible_idx]["TS"] if first_eligible_idx < len(work) else pd.NaT,
                "ZONE_FIRST_ELIGIBLE_INDEX": first_eligible_idx,
                "CONSTITUENT_SWING_TIMES": "|".join(str(x) for x in sorted(member_ts)),
            })

    rebuilt = pd.DataFrame(reconstructed)
    matched_rows, used = [], set()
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
        zone_id = f"{symbol}_{timeframe}_{z['ZONE_TYPE']}_{zidx+1:03d}"
        if len(candidates) != 1:
            matched_rows.append({
                "ZONE_ID": zone_id, "ZONE_TYPE": z["ZONE_TYPE"],
                "MATCH_STATUS": "NO_UNIQUE_RECONSTRUCTION",
                "ZONE_AVAILABLE_TIME": pd.NaT, "ZONE_FIRST_ELIGIBLE_TIME": pd.NaT,
                "ZONE_FIRST_ELIGIBLE_INDEX": None,
                "CONSTITUENT_SWING_COUNT": int(z["TOUCH_COUNT"]),
                "CONSTITUENT_SWING_TIMES": "",
            })
            continue
        ridx = candidates.index[0]
        used.add(ridx)
        r = candidates.iloc[0]
        matched_rows.append({
            "ZONE_ID": zone_id, "ZONE_TYPE": z["ZONE_TYPE"],
            "MATCH_STATUS": "MATCHED",
            "ZONE_AVAILABLE_TIME": r["ZONE_AVAILABLE_TIME"],
            "ZONE_FIRST_ELIGIBLE_TIME": r["ZONE_FIRST_ELIGIBLE_TIME"],
            "ZONE_FIRST_ELIGIBLE_INDEX": int(r["ZONE_FIRST_ELIGIBLE_INDEX"]),
            "CONSTITUENT_SWING_COUNT": int(r["TOUCH_COUNT_REBUILT"]),
            "CONSTITUENT_SWING_TIMES": r["CONSTITUENT_SWING_TIMES"],
        })
    matched = pd.DataFrame(matched_rows)
    out = zone_file.reset_index(drop=True).copy()
    for col in matched.columns:
        out.insert(0, col, matched[col]) if col == "ZONE_ID" else out.__setitem__(col, matched[col])
    return out

# ---------------------------- OVERLAP GROUPS ----------------------------

def add_overlap_groups(zones):
    n = len(zones)
    parent = list(range(n))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        for j in range(i + 1, n):
            a, b = zones.iloc[i], zones.iloc[j]
            if max(a["ZONE_LOWER"], b["ZONE_LOWER"]) <= min(a["ZONE_UPPER"], b["ZONE_UPPER"]):
                union(i, j)

    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    group_id = {}
    for k, members in enumerate(groups.values(), 1):
        gid = f"OVERLAP_GROUP_{k:02d}"
        for i in members:
            group_id[i] = gid

    rows = []
    for i, z in zones.iterrows():
        peers = [
            str(zones.iloc[j]["ZONE_ID"]) for j in range(n) if j != i
            and max(z["ZONE_LOWER"], zones.iloc[j]["ZONE_LOWER"]) <= min(z["ZONE_UPPER"], zones.iloc[j]["ZONE_UPPER"])
        ]
        rows.append({
            "OVERLAP_GROUP_ID": group_id[i],
            "OVERLAP_GROUP_SIZE": len(groups[find(i)]),
            "OVERLAPS_OTHER_ZONES": bool(peers),
            "OVERLAPPING_ZONE_IDS": "|".join(peers),
        })
    extra = pd.DataFrame(rows)
    result = zones.copy()
    for col in extra:
        result[col] = extra[col].values
    return result

# ---------------------------- APPROACHES AND VISITS ----------------------------

def detect_approaches(candles, zone, approach_pct):
    lower, upper, mid = float(zone["ZONE_LOWER"]), float(zone["ZONE_UPPER"]), float(zone["ZONE_MID"])
    dist = mid * approach_pct
    support = zone["ZONE_TYPE"] == "SUPPORT"
    active, start, records = False, None, []
    for i, c in candles.iterrows():
        inside = c["HIGH"] >= lower and c["LOW"] <= upper
        near = (c["LOW"] > upper and c["LOW"] <= upper + dist) if support else (
            c["HIGH"] < lower and c["HIGH"] >= lower - dist
        )
        if near and not inside:
            if not active:
                start, active = i, True
        elif active:
            records.append({"APPROACH_START": candles.iloc[start]["TS"], "APPROACH_END": candles.iloc[i-1]["TS"]})
            start, active = None, False
    if active:
        records.append({"APPROACH_START": candles.iloc[start]["TS"], "APPROACH_END": candles.iloc[len(candles)-1]["TS"]})
    return records

def detect_visits(candles, zone, bounce_pct, breakout_closes):
    lower, upper, mid = map(float, (zone["ZONE_LOWER"], zone["ZONE_UPPER"], zone["ZONE_MID"]))
    support = zone["ZONE_TYPE"] == "SUPPORT"
    inside = ((candles["HIGH"] >= lower) & (candles["LOW"] <= upper)).to_numpy()
    spans = []
    i = 0
    while i < len(inside):
        if not inside[i]:
            i += 1
            continue
        s = i
        while i + 1 < len(inside) and inside[i+1]:
            i += 1
        spans.append((s, i))
        i += 1

    records = []
    for visit_no, (s, e) in enumerate(spans, 1):
        next_start = spans[visit_no][0] if visit_no < len(spans) else len(candles)
        in_zone = candles.iloc[s:e+1]
        reaction_price = float(in_zone["LOW"].min() if support else in_zone["HIGH"].max())
        bounce_target = mid * (1 + bounce_pct) if support else mid * (1 - bounce_pct)
        breakout_side = "BELOW" if support else "ABOVE"

        bounce_idx = None
        breakout_idx = None
        consecutive = 0
        outcome = "UNRESOLVED"
        outcome_time = pd.NaT
        ambiguity_reason = ""

        for j in range(s, next_start):
            c = candles.iloc[j]
            beyond = c["CLOSE"] < lower if support else c["CLOSE"] > upper
            consecutive = consecutive + 1 if beyond else 0
            breakout_confirmed = consecutive >= breakout_closes
            bounce_hit = c["HIGH"] >= bounce_target if support else c["LOW"] <= bounce_target

            # A reaction target reached on the entry candle cannot be ordered
            # relative to the zone entry using OHLC alone.
            if j == s and bounce_hit:
                bounce_idx = j
                outcome = "AMBIGUOUS"
                outcome_time = c["TS"]
                ambiguity_reason = "BOUNCE_TARGET_REACHED_ON_ENTRY_CANDLE"
                break

            if bounce_hit and beyond:
                bounce_idx, breakout_idx = j, j
                outcome = "AMBIGUOUS"
                outcome_time = c["TS"]
                ambiguity_reason = "BOUNCE_TARGET_AND_BREAKOUT_SIDE_TRADED_ON_SAME_CANDLE"
                break
            if bounce_hit:
                bounce_idx = j
                outcome = "BOUNCE"
                outcome_time = c["TS"]
                break
            if breakout_confirmed:
                breakout_idx = j
                outcome = "BREAKOUT"
                outcome_time = c["TS"]
                break

        records.append({
            "VISIT_NUMBER": visit_no,
            "VISIT_START": candles.iloc[s]["TS"],
            "VISIT_END": candles.iloc[e]["TS"],
            "ZONE_ENTRY_CANDLE_COUNT": e - s + 1,
            "TOUCH_PRICE": round(reaction_price, 6),
            "TOUCH_PRICE_DEVIATION_PCT": round(abs(reaction_price - mid) / mid * 100, 6),
            "OUTCOME": outcome,
            "OUTCOME_TIME": outcome_time,
            "AMBIGUITY_REASON": ambiguity_reason,
            "BREAKOUT_SIDE": breakout_side if outcome == "BREAKOUT" else "",
            "BOUNCE_TARGET": round(bounce_target, 6),
            "_BREAKOUT_INDEX": breakout_idx,
            "_NEXT_VISIT_START": next_start,
        })
    return records

# ---------------------------- RETESTS ----------------------------

def detect_retests(candles, zone, visits, bounce_pct):
    lower, upper, mid = map(float, (zone["ZONE_LOWER"], zone["ZONE_UPPER"], zone["ZONE_MID"]))
    support = zone["ZONE_TYPE"] == "SUPPORT"
    breakout_visits = [(i, v) for i, v in enumerate(visits) if v["OUTCOME"] == "BREAKOUT" and v["_BREAKOUT_INDEX"] is not None]
    rows = []

    for k, (visit_idx, v) in enumerate(breakout_visits, 1):
        bidx = int(v["_BREAKOUT_INDEX"])
        next_breakout_idx = int(breakout_visits[k][1]["_BREAKOUT_INDEX"]) if k < len(breakout_visits) else len(candles)
        search_end = next_breakout_idx
        target = mid * (1 - bounce_pct) if support else mid * (1 + bounce_pct)
        retest_start = None
        result = "NO_RETEST_OBSERVED"
        result_time = pd.NaT
        ambiguity_reason = ""

        for j in range(bidx + 1, search_end):
            c = candles.iloc[j]
            touched = c["HIGH"] >= lower and c["LOW"] <= upper
            if retest_start is None:
                if not touched:
                    continue
                retest_start = j
                # Same-candle zone return and rejection target is ambiguous.
                rejection_same_candle = (c["LOW"] <= target) if support else (c["HIGH"] >= target)
                if rejection_same_candle:
                    result = "AMBIGUOUS_RETEST"
                    result_time = c["TS"]
                    ambiguity_reason = "RETEST_AND_REJECTION_TARGET_ON_SAME_CANDLE"
                    break

            failed = c["CLOSE"] > upper if support else c["CLOSE"] < lower
            if failed:
                # Require two consecutive closes back through the zone.
                if j + 1 < search_end:
                    c2 = candles.iloc[j+1]
                    failed2 = c2["CLOSE"] > upper if support else c2["CLOSE"] < lower
                    if failed2:
                        result, result_time = "FAILED_RETEST", c2["TS"]
                        break

            rejected = (c["LOW"] <= target) if support else (c["HIGH"] >= target)
            if rejected:
                result, result_time = "SUCCESSFUL_RETEST", c["TS"]
                break

        if retest_start is not None and result == "NO_RETEST_OBSERVED":
            result = "UNRESOLVED_RETEST"

        rows.append({
            "BREAKOUT_NUMBER": k,
            "BREAKOUT_VISIT_NUMBER": v["VISIT_NUMBER"],
            "BREAKOUT_TIME": candles.iloc[bidx]["TS"],
            "RETEST_TIME": candles.iloc[retest_start]["TS"] if retest_start is not None else pd.NaT,
            "RETEST_RESULT": result,
            "RESULT_TIME": result_time,
            "AMBIGUITY_REASON": ambiguity_reason,
            "EVALUATION_END_TIME": candles.iloc[search_end-1]["TS"] if search_end > bidx+1 else pd.NaT,
        })
    return rows

# ---------------------------- PRICE-LEVEL REPEATED BOUNCES ----------------------------

def cluster_reaction_prices(events, tolerance_pct):
    rows = []
    if events.empty:
        return pd.DataFrame(columns=[
            "ZONE_ID", "TOUCH_CLUSTER_ID", "TOUCH_CLUSTER_COUNT", "AVERAGE_REACTION_PRICE",
            "MIN_REACTION_PRICE", "MAX_REACTION_PRICE", "PRICE_LEVEL_TOLERANCE_PCT",
            "PATTERN", "VISIT_NUMBERS", "BOUNCE_TIMES"
        ])
    bounce_events = events.loc[events["OUTCOME"] == "BOUNCE"].copy()
    for zone_id, group in bounce_events.groupby("ZONE_ID"):
        pts = sorted(
            [(float(r["TOUCH_PRICE"]), int(r["VISIT_NUMBER"]), r["VISIT_START"])
             for _, r in group.iterrows()],
            key=lambda x: x[0]
        )
        clusters, current, anchor = [], [], None
        for item in pts:
            price = item[0]
            if anchor is None:
                current, anchor = [item], price
            elif abs(price - anchor) / abs(anchor) <= tolerance_pct:
                current.append(item)
            else:
                clusters.append(current)
                current, anchor = [item], price
        if current:
            clusters.append(current)
        for n, cluster in enumerate(clusters, 1):
            prices = [x[0] for x in cluster]
            avg = sum(prices) / len(prices)
            rows.append({
                "ZONE_ID": zone_id,
                "TOUCH_CLUSTER_ID": f"{zone_id}_BC{n:02d}",
                "TOUCH_CLUSTER_COUNT": len(cluster),
                "AVERAGE_REACTION_PRICE": round(avg, 6),
                "MIN_REACTION_PRICE": round(min(prices), 6),
                "MAX_REACTION_PRICE": round(max(prices), 6),
                "PRICE_LEVEL_TOLERANCE_PCT": tolerance_pct * 100,
                "PATTERN": "THREE_OR_MORE_BOUNCES" if len(cluster) >= 3 else (
                    "TWO_BOUNCES" if len(cluster) == 2 else "SINGLE_BOUNCE"
                ),
                "VISIT_NUMBERS": "|".join(str(x[1]) for x in cluster),
                "BOUNCE_TIMES": "|".join(str(x[2]) for x in cluster),
            })
    return pd.DataFrame(rows)

# ---------------------------- CONFIRMED REVERSALS ----------------------------

def detect_reversals(candles, swings, pivot_window):
    sw = swings.copy()
    sw["SWING_HIGH"] = bool_series(sw["SWING_HIGH"])
    sw["SWING_LOW"] = bool_series(sw["SWING_LOW"])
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
    used_bull, used_bear = set(), set()
    for i, c in candles.iterrows():
        confirmed_h = [x for x in highs if x[0] <= i]
        confirmed_l = [x for x in lows if x[0] <= i]
        if len(confirmed_h) < 2 or len(confirmed_l) < 2:
            continue
        h1, h2 = confirmed_h[-2][2], confirmed_h[-1][2]
        l1, l2 = confirmed_l[-2][2], confirmed_l[-1][2]
        latest_h, latest_l = confirmed_h[-1], confirmed_l[-1]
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

def link_reversals_to_repeated_bounces(reversals, visits, zones):
    result = reversals.copy()
    if result.empty:
        result["REVERSAL_AFTER_REPEATED_TOUCH"] = pd.Series(dtype=bool)
        result["RELATED_ZONE_IDS"] = pd.Series(dtype=str)
        result["PRIOR_CONFIRMED_BOUNCE_COUNT"] = pd.Series(dtype=int)
        result["RELATIONSHIP_NOTE"] = pd.Series(dtype=str)
        return result

    related_ids, counts, flags, notes = [], [], [], []
    for _, rev in result.iterrows():
        compatible_type = "SUPPORT" if rev["REVERSAL_TYPE"] == "BULLISH" else "RESISTANCE"
        related, max_count = [], 0
        for _, z in zones.iterrows():
            if z["ZONE_TYPE"] != compatible_type or z["ZONE_FIRST_ELIGIBLE_TIME"] is pd.NaT:
                continue
            if pd.isna(z["ZONE_FIRST_ELIGIBLE_TIME"]) or z["ZONE_FIRST_ELIGIBLE_TIME"] > rev["BREAK_TIME"]:
                continue
            g = visits[
                (visits["ZONE_ID"] == z["ZONE_ID"])
                & (visits["OUTCOME"] == "BOUNCE")
                & (visits["OUTCOME_TIME"] < rev["BREAK_TIME"])
            ]
            if len(g) >= 2:
                related.append(str(z["ZONE_ID"]))
                max_count = max(max_count, len(g))
        related_ids.append("|".join(related))
        counts.append(max_count)
        flags.append(bool(related))
        notes.append("TEMPORAL_ASSOCIATION_NOT_CAUSAL" if related else "NO_PRIOR_REPEATED_CONFIRMED_BOUNCES")
    result["REVERSAL_AFTER_REPEATED_TOUCH"] = flags
    result["RELATED_ZONE_IDS"] = related_ids
    result["PRIOR_CONFIRMED_BOUNCE_COUNT"] = counts
    result["RELATIONSHIP_NOTE"] = notes
    return result

# ---------------------------- MAIN ----------------------------

def run(args):
    candles, swings, zone_file = load_inputs(args.candles, args.swings, args.zones)
    zones = reconstruct_zones(swings, zone_file, args.symbol, args.timeframe,
                              args.cluster_tolerance, args.pivot_window)
    if not (zones["MATCH_STATUS"] == "MATCHED").all():
        bad = zones.loc[zones["MATCH_STATUS"] != "MATCHED",
                        ["ZONE_ID", "ZONE_TYPE", "ZONE_MID", "TOUCH_COUNT"]]
        raise ValueError("Not all zones reconstructed uniquely. No interaction analysis run.\n" + bad.to_string(index=False))

    zones = add_overlap_groups(zones)
    all_visits, all_approaches, all_retests = [], [], []
    for _, zone in zones.iterrows():
        start_idx = int(zone["ZONE_FIRST_ELIGIBLE_INDEX"])
        eligible = candles.iloc[start_idx:].reset_index(drop=True)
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
                "ZONE_AVAILABLE_TIME": zone["ZONE_AVAILABLE_TIME"],
                "ZONE_FIRST_ELIGIBLE_TIME": zone["ZONE_FIRST_ELIGIBLE_TIME"],
                "OVERLAP_GROUP_ID": zone["OVERLAP_GROUP_ID"],
                "OVERLAP_GROUP_SIZE": zone["OVERLAP_GROUP_SIZE"],
                "OVERLAPS_OTHER_ZONES": zone["OVERLAPS_OTHER_ZONES"],
                "OVERLAPPING_ZONE_IDS": zone["OVERLAPPING_ZONE_IDS"],
            })
            all_visits.append(row)
        for r in detect_retests(eligible, zone, visits, args.bounce_pct):
            all_retests.append({"ZONE_ID": zone["ZONE_ID"], "ZONE_TYPE": zone["ZONE_TYPE"], **r})

    visits_df = pd.DataFrame(all_visits)
    approaches_df = pd.DataFrame(all_approaches)
    retests_df = pd.DataFrame(all_retests)
    if visits_df.empty:
        visits_df = pd.DataFrame(columns=["ZONE_ID", "ZONE_TYPE", "VISIT_NUMBER", "VISIT_START", "VISIT_END", "TOUCH_PRICE", "OUTCOME", "OUTCOME_TIME"])
    if approaches_df.empty:
        approaches_df = pd.DataFrame(columns=["ZONE_ID", "ZONE_TYPE", "APPROACH_NUMBER", "APPROACH_START", "APPROACH_END"])
    if retests_df.empty:
        retests_df = pd.DataFrame(columns=["ZONE_ID", "ZONE_TYPE", "BREAKOUT_TIME", "RETEST_TIME", "RETEST_RESULT"])
    touch_clusters = cluster_reaction_prices(visits_df, args.price_tolerance_pct)
    reversal_df = detect_reversals(candles, swings, args.pivot_window)
    reversal_df = link_reversals_to_repeated_bounces(reversal_df, visits_df, zones)

    summary_rows = []
    for _, z in zones.iterrows():
        g = visits_df[visits_df["ZONE_ID"] == z["ZONE_ID"]]
        n = len(g)
        b = int((g["OUTCOME"] == "BOUNCE").sum())
        br = int((g["OUTCOME"] == "BREAKOUT").sum())
        amb = int((g["OUTCOME"].isin(["AMBIGUOUS"])).sum())
        unresolved = int((g["OUTCOME"] == "UNRESOLVED").sum())
        denom = n - amb - unresolved
        tc = touch_clusters[touch_clusters["ZONE_ID"] == z["ZONE_ID"]] if not touch_clusters.empty else pd.DataFrame()
        ag = approaches_df[approaches_df["ZONE_ID"] == z["ZONE_ID"]]
        rg = retests_df[retests_df["ZONE_ID"] == z["ZONE_ID"]]
        reversal_links = reversal_df[
            reversal_df["RELATED_ZONE_IDS"].fillna("").str.split("|", regex=False).apply(lambda ids: str(z["ZONE_ID"]) in ids)
        ] if not reversal_df.empty else pd.DataFrame()
        summary_rows.append({
            "ZONE_ID": z["ZONE_ID"], "ZONE_TYPE": z["ZONE_TYPE"],
            "ZONE_AVAILABLE_TIME": z["ZONE_AVAILABLE_TIME"],
            "ZONE_FIRST_ELIGIBLE_TIME": z["ZONE_FIRST_ELIGIBLE_TIME"],
            "OVERLAP_GROUP_ID": z["OVERLAP_GROUP_ID"],
            "OVERLAP_GROUP_SIZE": z["OVERLAP_GROUP_SIZE"],
            "APPROACH_COUNT": len(ag),
            "ZONE_VISIT_COUNT": n,
            "REPEATED_ZONE_VISIT_COUNT": max(0, n - 1),
            "BOUNCE_COUNT": b, "BREAKOUT_COUNT": br,
            "RETEST_EVENT_COUNT": int(rg["RETEST_TIME"].notna().sum()),
            "SUCCESSFUL_RETEST_COUNT": int((rg["RETEST_RESULT"] == "SUCCESSFUL_RETEST").sum()),
            "FAILED_RETEST_COUNT": int((rg["RETEST_RESULT"] == "FAILED_RETEST").sum()),
            "UNRESOLVED_RETEST_COUNT": int((rg["RETEST_RESULT"] == "UNRESOLVED_RETEST").sum()),
            "AMBIGUOUS_RETEST_COUNT": int((rg["RETEST_RESULT"] == "AMBIGUOUS_RETEST").sum()),
            "NO_RETEST_OBSERVED_COUNT": int((rg["RETEST_RESULT"] == "NO_RETEST_OBSERVED").sum()),
            "AMBIGUOUS_VISIT_COUNT": amb, "UNRESOLVED_VISIT_COUNT": unresolved,
            "ELIGIBLE_OUTCOME_COUNT": denom,
            "BOUNCE_RATE_PCT": round(b / denom * 100, 2) if denom else None,
            "BREAKOUT_RATE_PCT": round(br / denom * 100, 2) if denom else None,
            "REPEATED_BOUNCE_COUNT": max(0, b - 1),
            "BOUNCE_PRICE_CLUSTER_COUNT": len(tc),
            "TWO_BOUNCE_PRICE_PATTERN_COUNT": int((tc["TOUCH_CLUSTER_COUNT"] == 2).sum()) if not tc.empty else 0,
            "THREE_PLUS_BOUNCE_PRICE_PATTERN_COUNT": int((tc["TOUCH_CLUSTER_COUNT"] >= 3).sum()) if not tc.empty else 0,
            "REVERSAL_AFTER_REPEATED_TOUCH": not reversal_links.empty,
            "RELATED_REVERSAL_COUNT": len(reversal_links),
            "OVERLAPPING_ZONE_COUNT": int(z["OVERLAP_GROUP_SIZE"]) - 1,
            "AGGREGATE_COUNTS_ARE_ZONE_LEVEL_NOT_INDEPENDENT": True,
        })
    summary = pd.DataFrame(summary_rows)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"{args.symbol}_{args.timeframe}"
    outputs = {
        f"{prefix}_phase2e_v2_zone_reconstruction.csv": zones,
        f"{prefix}_phase2e_v2_zone_interactions.csv": visits_df,
        f"{prefix}_phase2e_v2_approaches.csv": approaches_df,
        f"{prefix}_phase2e_v2_retests.csv": retests_df,
        f"{prefix}_phase2e_v2_price_touch_clusters.csv": touch_clusters,
        f"{prefix}_phase2e_v2_trend_reversals.csv": reversal_df,
        f"{prefix}_phase2e_v2_summary.csv": summary,
    }
    for filename, frame in outputs.items():
        frame.to_csv(args.output_dir / filename, index=False)

    print("=" * 68)
    print(f"SUPPORT & RESISTANCE - PHASE 2E VERSION 2 | {args.symbol} {args.timeframe}")
    print("=" * 68)
    print(f"Candles: {len(candles)} | Zones reconstructed: {(zones['MATCH_STATUS'] == 'MATCHED').sum()}/{len(zones)}")
    print(f"Zone visits: {len(visits_df)} | Approaches: {len(approaches_df)} | Retests: {len(retests_df)}")
    print(f"Confirmed trend reversals: {len(reversal_df)}")
    if not visits_df.empty:
        print("\nVisit outcomes:")
        print(visits_df["OUTCOME"].value_counts().to_string())
    if not retests_df.empty:
        print("\nRetest outcomes:")
        print(retests_df["RETEST_RESULT"].value_counts().to_string())
    print(f"\nReports saved to: {args.output_dir}")
    print("Zone interactions start on the candle AFTER the final swing-confirmation candle.")
    print("Repeated price clusters include confirmed bounces only.")
    print("Overlapping zone counts remain zone-level and are not independent market-event counts.")
    print("Input files were read only; frozen generators and original CSVs were not modified.")

def parse_args():
    p = argparse.ArgumentParser(description="Independent read-only Phase 2E V2 historical interaction validator.")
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
