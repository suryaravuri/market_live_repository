"""Confirmed-swing Fibonacci retracement and extension analysis.

Signals are analytical scanner outputs only. They are not broker orders and
are not represented as validated trading probabilities.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config.settings import PROJECT_ROOT
from scanner.production.structure_engine import detect_swings


FIBONACCI_DIR = PROJECT_ROOT / "data" / "production_structure" / "fibonacci"
RETRACEMENT_RATIOS = (0.236, 0.382, 0.500, 0.618, 0.786)
EXTENSION_RATIOS = (1.272, 1.618, 2.000)
EVIDENCE_STATUS = "RESEARCH_SIGNAL_NOT_BACKTEST_VALIDATED"

FIBONACCI_LEVEL_COLUMNS = [
    "SYMBOL",
    "TIMEFRAME",
    "IMPULSE_DIRECTION",
    "SWING_START_TIMESTAMP",
    "SWING_END_TIMESTAMP",
    "SWING_START_PRICE",
    "SWING_END_PRICE",
    "LEVEL_CATEGORY",
    "FIBONACCI_RATIO",
    "LEVEL_PRICE",
    "CURRENT_CLOSE",
    "DISTANCE_FROM_CLOSE_PCT",
    "IS_NEAREST_RETRACEMENT",
    "IS_NEXT_EXTENSION",
    "SETUP",
    "EVIDENCE_STATUS",
]


def _timestamp_value(value: Any) -> str | None:
    if pd.isna(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _confirmed_pivots(frame: pd.DataFrame, window: int) -> list[dict[str, Any]]:
    marked = detect_swings(frame, window=window)
    pivots: list[dict[str, Any]] = []

    for index, row in marked.iterrows():
        is_high = bool(row["SWING_HIGH"])
        is_low = bool(row["SWING_LOW"])

        # An outside candle flagged as both is ambiguous as an impulse anchor.
        if is_high == is_low:
            continue

        kind = "HIGH" if is_high else "LOW"
        price = float(row["high"] if is_high else row["low"])
        timestamp = row.get("timestamp")

        point = {
            "index": int(index),
            "kind": kind,
            "price": price,
            "timestamp": _timestamp_value(timestamp),
        }

        # Consecutive same-type pivots are compressed to the more extreme one.
        if pivots and pivots[-1]["kind"] == kind:
            previous = pivots[-1]
            more_extreme = (
                price >= previous["price"]
                if kind == "HIGH"
                else price <= previous["price"]
            )
            if more_extreme:
                pivots[-1] = point
        else:
            pivots.append(point)

    return pivots


def _empty_summary(current_close: float | None, window: int) -> dict[str, Any]:
    return {
        "IMPULSE_DIRECTION": "UNAVAILABLE",
        "SWING_START_TIMESTAMP": None,
        "SWING_END_TIMESTAMP": None,
        "SWING_START_PRICE": None,
        "SWING_END_PRICE": None,
        "CURRENT_CLOSE": current_close,
        "FIBONACCI_SETUP": "INSUFFICIENT_SWINGS",
        "FIBONACCI_CONFIRMATION": "NONE",
        "NEAREST_RETRACEMENT_RATIO": None,
        "NEAREST_RETRACEMENT_PRICE": None,
        "NEAREST_RETRACEMENT_DISTANCE_PCT": None,
        "NEXT_EXTENSION_RATIO": None,
        "NEXT_EXTENSION_PRICE": None,
        "SWING_WINDOW": window,
        "EVIDENCE_STATUS": EVIDENCE_STATUS,
    }


def build_fibonacci_snapshot(
    frame: pd.DataFrame,
    symbol: str,
    timeframe: str,
    *,
    swing_window: int = 5,
    tolerance_pct: float = 0.005,
) -> dict[str, Any]:
    """Build levels from the latest alternating pair of confirmed swing pivots.

    Retracement setup confirmation requires the latest candle to touch a level
    and close back through it in the impulse direction. swing_window requires
    that many candles to the right of a pivot, preventing an unconfirmed latest
    high/low from being used.
    """
    if frame.empty:
        return {
            "summary": _empty_summary(None, swing_window),
            "levels": [],
        }
    if swing_window < 1:
        raise ValueError("Fibonacci swing_window must be at least 1")
    if not np.isfinite(tolerance_pct) or tolerance_pct <= 0:
        raise ValueError("Fibonacci tolerance_pct must be finite and positive")

    required = {"open", "high", "low", "close"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Fibonacci input is missing columns: {sorted(missing)}")

    data = frame.copy().reset_index(drop=True)
    for column in required:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    if data[list(required)].isna().any().any():
        raise ValueError("Fibonacci OHLC inputs must be finite and non-null")
    if not np.isfinite(data[list(required)].to_numpy(dtype=float)).all():
        raise ValueError("Fibonacci OHLC inputs must be finite")
    if (data[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Fibonacci OHLC inputs must be positive")
    if (data["high"] < data["low"]).any():
        raise ValueError("Fibonacci high cannot be lower than low")
    if (
        (data["open"] > data["high"])
        | (data["open"] < data["low"])
        | (data["close"] > data["high"])
        | (data["close"] < data["low"])
    ).any():
        raise ValueError("Fibonacci open/close must be inside candle high/low")

    current = data.iloc[-1]
    current_close = float(current["close"])
    pivots = _confirmed_pivots(data, swing_window)
    if len(pivots) < 2:
        return {
            "summary": _empty_summary(current_close, swing_window),
            "levels": [],
        }

    start, end = pivots[-2], pivots[-1]
    if start["kind"] == end["kind"]:
        return {
            "summary": _empty_summary(current_close, swing_window),
            "levels": [],
        }

    bullish_impulse = start["kind"] == "LOW" and end["kind"] == "HIGH"
    bearish_impulse = start["kind"] == "HIGH" and end["kind"] == "LOW"
    if not (bullish_impulse or bearish_impulse):
        return {
            "summary": _empty_summary(current_close, swing_window),
            "levels": [],
        }

    impulse_low = min(start["price"], end["price"])
    impulse_high = max(start["price"], end["price"])
    impulse_range = impulse_high - impulse_low
    if not np.isfinite(impulse_range) or impulse_range <= 0:
        return {
            "summary": _empty_summary(current_close, swing_window),
            "levels": [],
        }

    direction = "UP" if bullish_impulse else "DOWN"
    raw_retracements: list[dict[str, float]] = []
    raw_extensions: list[dict[str, float]] = []

    for ratio in RETRACEMENT_RATIOS:
        level_price = (
            impulse_high - impulse_range * ratio
            if bullish_impulse
            else impulse_low + impulse_range * ratio
        )
        raw_retracements.append(
            {"ratio": ratio, "price": float(level_price)}
        )

    for ratio in EXTENSION_RATIOS:
        level_price = (
            impulse_low + impulse_range * ratio
            if bullish_impulse
            else impulse_high - impulse_range * ratio
        )
        raw_extensions.append(
            {"ratio": ratio, "price": float(level_price)}
        )

    def tolerance_for(price: float) -> float:
        return max(abs(price) * tolerance_pct, 1e-9)

    touched = [
        level
        for level in raw_retracements
        if float(current["low"]) <= level["price"] + tolerance_for(level["price"])
        and float(current["high"]) >= level["price"] - tolerance_for(level["price"])
    ]
    nearest_pool = touched if touched else raw_retracements
    nearest = min(
        nearest_pool,
        key=lambda level: abs(current_close - level["price"]),
    )
    nearest_distance_pct = (
        abs(current_close - nearest["price"]) / abs(nearest["price"]) * 100.0
    )
    level_tolerance = tolerance_for(nearest["price"])

    if bullish_impulse and current_close < impulse_low - level_tolerance:
        setup = "BULLISH_SWING_INVALIDATED"
        confirmation = "NONE"
    elif bearish_impulse and current_close > impulse_high + level_tolerance:
        setup = "BEARISH_SWING_INVALIDATED"
        confirmation = "NONE"
    elif bullish_impulse and current_close > impulse_high + level_tolerance:
        setup = "BULLISH_BREAKOUT_ABOVE_SWING"
        confirmation = "BREAKOUT"
    elif bearish_impulse and current_close < impulse_low - level_tolerance:
        setup = "BEARISH_BREAKDOWN_BELOW_SWING"
        confirmation = "BREAKDOWN"
    elif (
        touched
        and bullish_impulse
        and current_close > nearest["price"]
        and current_close > float(current["open"])
    ):
        setup = "BULLISH_RETRACEMENT_REJECTION"
        confirmation = "BULLISH_REJECTION"
    elif (
        touched
        and bearish_impulse
        and current_close < nearest["price"]
        and current_close < float(current["open"])
    ):
        setup = "BEARISH_RETRACEMENT_REJECTION"
        confirmation = "BEARISH_REJECTION"
    elif touched:
        setup = "RETRACEMENT_ZONE_WATCH"
        confirmation = "UNCONFIRMED"
    else:
        setup = "WAITING_FOR_RETRACEMENT"
        confirmation = "NONE"

    eligible_extensions = [
        level
        for level in raw_extensions
        if (
            level["price"] > current_close
            if bullish_impulse
            else level["price"] < current_close
        )
    ]
    next_extension = (
        min(eligible_extensions, key=lambda level: level["price"])
        if bullish_impulse and eligible_extensions
        else max(eligible_extensions, key=lambda level: level["price"])
        if bearish_impulse and eligible_extensions
        else None
    )

    summary = {
        "IMPULSE_DIRECTION": direction,
        "SWING_START_TIMESTAMP": start["timestamp"],
        "SWING_END_TIMESTAMP": end["timestamp"],
        "SWING_START_PRICE": float(start["price"]),
        "SWING_END_PRICE": float(end["price"]),
        "CURRENT_CLOSE": current_close,
        "FIBONACCI_SETUP": setup,
        "FIBONACCI_CONFIRMATION": confirmation,
        "NEAREST_RETRACEMENT_RATIO": float(nearest["ratio"]),
        "NEAREST_RETRACEMENT_PRICE": float(nearest["price"]),
        "NEAREST_RETRACEMENT_DISTANCE_PCT": float(nearest_distance_pct),
        "NEXT_EXTENSION_RATIO": (
            float(next_extension["ratio"]) if next_extension else None
        ),
        "NEXT_EXTENSION_PRICE": (
            float(next_extension["price"]) if next_extension else None
        ),
        "SWING_WINDOW": swing_window,
        "EVIDENCE_STATUS": EVIDENCE_STATUS,
    }

    level_rows = []
    for category, collection in (
        ("RETRACEMENT", raw_retracements),
        ("EXTENSION", raw_extensions),
    ):
        for level in collection:
            price = float(level["price"])
            level_rows.append(
                {
                    "SYMBOL": symbol.upper(),
                    "TIMEFRAME": timeframe,
                    "IMPULSE_DIRECTION": direction,
                    "SWING_START_TIMESTAMP": start["timestamp"],
                    "SWING_END_TIMESTAMP": end["timestamp"],
                    "SWING_START_PRICE": float(start["price"]),
                    "SWING_END_PRICE": float(end["price"]),
                    "LEVEL_CATEGORY": category,
                    "FIBONACCI_RATIO": float(level["ratio"]),
                    "LEVEL_PRICE": price,
                    "CURRENT_CLOSE": current_close,
                    "DISTANCE_FROM_CLOSE_PCT": (
                        abs(current_close - price) / abs(price) * 100.0
                    ),
                    "IS_NEAREST_RETRACEMENT": int(
                        category == "RETRACEMENT"
                        and level["ratio"] == nearest["ratio"]
                    ),
                    "IS_NEXT_EXTENSION": int(
                        category == "EXTENSION"
                        and next_extension is not None
                        and level["ratio"] == next_extension["ratio"]
                    ),
                    "SETUP": setup,
                    "EVIDENCE_STATUS": EVIDENCE_STATUS,
                }
            )

    return {"summary": summary, "levels": level_rows}


def attach_fibonacci_summary(
    frame: pd.DataFrame,
    summary: dict[str, Any],
) -> pd.DataFrame:
    """Attach the current Fibonacci snapshot to the final indicator row only."""
    out = frame.copy()
    fields = {
        "FIBONACCI_DIRECTION": summary.get("IMPULSE_DIRECTION"),
        "FIBONACCI_SETUP": summary.get("FIBONACCI_SETUP"),
        "FIBONACCI_NEAREST_RATIO": summary.get("NEAREST_RETRACEMENT_RATIO"),
        "FIBONACCI_NEAREST_LEVEL": summary.get("NEAREST_RETRACEMENT_PRICE"),
        "FIBONACCI_DISTANCE_PCT": summary.get("NEAREST_RETRACEMENT_DISTANCE_PCT"),
        "FIBONACCI_NEXT_EXTENSION_RATIO": summary.get("NEXT_EXTENSION_RATIO"),
        "FIBONACCI_NEXT_EXTENSION_PRICE": summary.get("NEXT_EXTENSION_PRICE"),
    }
    for column, value in fields.items():
        out[column] = None
        if not out.empty:
            out.loc[out.index[-1], column] = value

    if not out.empty:
        ichimoku = str(out.iloc[-1].get("ICHIMOKU_ALIGNMENT", ""))
        fib_setup = str(summary.get("FIBONACCI_SETUP", ""))
        if ichimoku == "BULLISH" and fib_setup == "BULLISH_RETRACEMENT_REJECTION":
            confluence = "BULLISH_CONFLUENCE"
        elif ichimoku == "BEARISH" and fib_setup == "BEARISH_RETRACEMENT_REJECTION":
            confluence = "BEARISH_CONFLUENCE"
        elif ichimoku == "BULLISH":
            confluence = "ICHIMOKU_BULLISH_ONLY"
        elif ichimoku == "BEARISH":
            confluence = "ICHIMOKU_BEARISH_ONLY"
        elif fib_setup == "BULLISH_RETRACEMENT_REJECTION":
            confluence = "FIBONACCI_BULLISH_ONLY"
        elif fib_setup == "BEARISH_RETRACEMENT_REJECTION":
            confluence = "FIBONACCI_BEARISH_ONLY"
        else:
            confluence = "NO_CONFIRMED_CONFLUENCE"
        out.loc[out.index[-1], "TECHNICAL_CONFLUENCE"] = confluence
    else:
        out["TECHNICAL_CONFLUENCE"] = None
    return out


def write_fibonacci_levels(
    snapshot: dict[str, Any],
    symbol: str,
    timeframe: str,
    output_dir: Path = FIBONACCI_DIR,
) -> Path:
    """Write the current run's derived levels to the production output folder."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{symbol.upper()}_{timeframe}_fibonacci.csv"
    levels = pd.DataFrame(
        snapshot.get("levels", []),
        columns=FIBONACCI_LEVEL_COLUMNS,
    )
    levels.to_csv(path, index=False)
    return path
