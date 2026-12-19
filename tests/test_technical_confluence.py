import pandas as pd
import pytest

from scanner.production.fibonacci_engine import (
    attach_fibonacci_summary,
    build_fibonacci_snapshot,
)
from scanner.production.ichimoku_engine import add_ichimoku_columns


def make_trending_candles(n=140):
    close = [100.0 + index * 0.25 for index in range(n)]
    return pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=n, freq="D", tz="UTC"),
        "open": close,
        "high": [value + 1.0 for value in close],
        "low": [value - 1.0 for value in close],
        "close": close,
        "volume": [1000] * n,
    })


def make_fibonacci_rejection_candles():
    close = [105, 100, 95, 90, 85, 90, 96, 103, 110, 118, 130, 107, 109]
    opening = close.copy()
    opening[-1] = 108
    return pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=len(close), freq="D", tz="UTC"),
        "open": opening,
        "high": [value + 1 for value in close],
        "low": [value - 1 for value in close],
        "close": close,
        "volume": [1000] * len(close),
    })


def test_ichimoku_warmup_and_standard_columns():
    result = add_ichimoku_columns(make_trending_candles())

    assert result["ICHIMOKU_TENKAN"].iloc[8:].notna().all()
    assert result["ICHIMOKU_KIJUN"].iloc[25:].notna().all()
    assert result["ICHIMOKU_PROJECTED_SENKOU_B"].iloc[51:].notna().all()
    assert result["ICHIMOKU_SENKOU_B"].iloc[:77].isna().all()
    assert result["ICHIMOKU_SENKOU_B"].iloc[77:].notna().all()


def test_ichimoku_historical_rows_do_not_use_future_candles():
    original = make_trending_candles(120)
    extended = pd.concat(
        [original, make_trending_candles(8).assign(
            timestamp=pd.date_range("2025-05-01", periods=8, freq="D", tz="UTC"),
            close=[160 + i for i in range(8)],
            open=[160 + i for i in range(8)],
            high=[161 + i for i in range(8)],
            low=[159 + i for i in range(8)],
        )],
        ignore_index=True,
    )

    before = add_ichimoku_columns(original)
    after = add_ichimoku_columns(extended)
    columns = [
        "ICHIMOKU_TENKAN",
        "ICHIMOKU_KIJUN",
        "ICHIMOKU_SENKOU_A",
        "ICHIMOKU_SENKOU_B",
        "ICHIMOKU_CLOUD_POSITION",
        "ICHIMOKU_CHIKOU_CONFIRMATION",
        "ICHIMOKU_ALIGNMENT",
    ]

    for column in columns:
        left = before[column].reset_index(drop=True)
        right = after[column].iloc[:len(original)].reset_index(drop=True)
        pd.testing.assert_series_equal(left, right, check_names=False)


def test_fibonacci_uses_latest_confirmed_swing_pair_and_rejection():
    snapshot = build_fibonacci_snapshot(
        make_fibonacci_rejection_candles(),
        "TEST",
        "1d",
        swing_window=2,
    )
    summary = snapshot["summary"]

    assert summary["IMPULSE_DIRECTION"] == "UP"
    assert summary["FIBONACCI_SETUP"] == "BULLISH_RETRACEMENT_REJECTION"
    assert summary["FIBONACCI_CONFIRMATION"] == "BULLISH_REJECTION"
    assert summary["NEAREST_RETRACEMENT_RATIO"] == pytest.approx(0.5)
    assert summary["NEAREST_RETRACEMENT_PRICE"] == pytest.approx(107.5)
    assert summary["NEXT_EXTENSION_RATIO"] == pytest.approx(1.272)
    assert len(snapshot["levels"]) == 8
    assert all(
        row["EVIDENCE_STATUS"] == "RESEARCH_SIGNAL_NOT_BACKTEST_VALIDATED"
        for row in snapshot["levels"]
    )


def test_fibonacci_requires_two_confirmed_alternating_swings():
    frame = make_trending_candles(60)
    snapshot = build_fibonacci_snapshot(frame, "TEST", "1d", swing_window=5)

    assert snapshot["summary"]["FIBONACCI_SETUP"] == "INSUFFICIENT_SWINGS"
    assert snapshot["levels"] == []


def test_fibonacci_rejects_invalid_tolerance():
    with pytest.raises(ValueError, match="tolerance_pct"):
        build_fibonacci_snapshot(
            make_fibonacci_rejection_candles(),
            "TEST",
            "1d",
            swing_window=2,
            tolerance_pct=0,
        )


def test_combined_confluence_requires_both_models():
    frame = pd.DataFrame({
        "close": [109.0],
        "ICHIMOKU_ALIGNMENT": ["BULLISH"],
    })
    summary = {
        "IMPULSE_DIRECTION": "UP",
        "FIBONACCI_SETUP": "BULLISH_RETRACEMENT_REJECTION",
        "NEAREST_RETRACEMENT_RATIO": 0.5,
        "NEAREST_RETRACEMENT_PRICE": 107.5,
        "NEAREST_RETRACEMENT_DISTANCE_PCT": 1.3953,
        "NEXT_EXTENSION_RATIO": 1.272,
        "NEXT_EXTENSION_PRICE": 143.784,
    }

    result = attach_fibonacci_summary(frame, summary)

    assert result.iloc[-1]["TECHNICAL_CONFLUENCE"] == "BULLISH_CONFLUENCE"
    assert result.iloc[-1]["FIBONACCI_SETUP"] == "BULLISH_RETRACEMENT_REJECTION"


def test_fibonacci_and_ichimoku_inputs_are_validated():
    invalid = make_trending_candles()
    invalid.loc[5, "high"] = 0
    with pytest.raises(ValueError):
        add_ichimoku_columns(invalid)
