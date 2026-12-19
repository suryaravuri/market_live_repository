"""Causal Ichimoku Cloud calculations for the production scanner.

The displayed cloud is aligned to the candle where it is visible (the raw
Senkou values are shifted forward by the standard 26-candle displacement).
Projected cloud values are exposed separately. Chikou confirmation compares
the current close with the close 26 candles ago; no future close is used.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def add_ichimoku_columns(
    frame: pd.DataFrame,
    *,
    conversion_period: int = 9,
    base_period: int = 26,
    span_b_period: int = 52,
    displacement: int = 26,
) -> pd.DataFrame:
    """Return a copy of frame with standard Ichimoku fields appended."""
    if frame.empty:
        raise ValueError("Ichimoku input frame is empty")

    periods = (conversion_period, base_period, span_b_period, displacement)
    if any(period <= 0 for period in periods):
        raise ValueError("Ichimoku periods and displacement must be positive")
    if not (conversion_period <= base_period <= span_b_period):
        raise ValueError("Ichimoku periods must satisfy conversion <= base <= span B")

    required = {"high", "low", "close"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Ichimoku input is missing columns: {sorted(missing)}")

    out = frame.copy()
    high = pd.to_numeric(out["high"], errors="coerce").astype(float)
    low = pd.to_numeric(out["low"], errors="coerce").astype(float)
    close = pd.to_numeric(out["close"], errors="coerce").astype(float)

    values = np.column_stack((high.to_numpy(), low.to_numpy(), close.to_numpy()))
    if not np.isfinite(values).all():
        raise ValueError("Ichimoku OHLC inputs must be finite and non-null")
    if (high <= 0).any() or (low <= 0).any() or (close <= 0).any():
        raise ValueError("Ichimoku OHLC inputs must be positive")
    if (high < low).any() or (close > high).any() or (close < low).any():
        raise ValueError("Ichimoku OHLC values are inconsistent")

    def midpoint(period: int) -> pd.Series:
        rolling_high = high.rolling(period, min_periods=period).max()
        rolling_low = low.rolling(period, min_periods=period).min()
        return (rolling_high + rolling_low) / 2.0

    tenkan = midpoint(conversion_period)
    kijun = midpoint(base_period)

    # Raw spans are calculated now and projected forward by displacement.
    projected_span_a = (tenkan + kijun) / 2.0
    projected_span_b = midpoint(span_b_period)

    # Align the displayed cloud to the candle where that cloud is visible.
    visible_span_a = projected_span_a.shift(displacement)
    visible_span_b = projected_span_b.shift(displacement)
    cloud_top = pd.concat([visible_span_a, visible_span_b], axis=1).max(axis=1)
    cloud_bottom = pd.concat([visible_span_a, visible_span_b], axis=1).min(axis=1)

    cloud_position = pd.Series("INSUFFICIENT_DATA", index=out.index, dtype="object")
    cloud_ready = cloud_top.notna() & cloud_bottom.notna()
    cloud_position.loc[cloud_ready & (close > cloud_top)] = "ABOVE_CLOUD"
    cloud_position.loc[cloud_ready & (close < cloud_bottom)] = "BELOW_CLOUD"
    cloud_position.loc[
        cloud_ready & (close >= cloud_bottom) & (close <= cloud_top)
    ] = "INSIDE_CLOUD"

    tk_cross = pd.Series("NO_CROSS", index=out.index, dtype="object")
    bullish_cross = (tenkan > kijun) & (tenkan.shift(1) <= kijun.shift(1))
    bearish_cross = (tenkan < kijun) & (tenkan.shift(1) >= kijun.shift(1))
    tk_cross.loc[bullish_cross.fillna(False)] = "BULLISH_CROSS"
    tk_cross.loc[bearish_cross.fillna(False)] = "BEARISH_CROSS"
    tk_cross.loc[tenkan.isna() | kijun.isna()] = "INSUFFICIENT_DATA"

    chikou_confirmation = pd.Series(
        "INSUFFICIENT_DATA", index=out.index, dtype="object"
    )
    past_close = close.shift(displacement)
    chikou_ready = past_close.notna()
    chikou_confirmation.loc[chikou_ready & (close > past_close)] = "BULLISH"
    chikou_confirmation.loc[chikou_ready & (close < past_close)] = "BEARISH"
    chikou_confirmation.loc[chikou_ready & (close == past_close)] = "NEUTRAL"

    projected_bias = pd.Series(
        "INSUFFICIENT_DATA", index=out.index, dtype="object"
    )
    projected_ready = projected_span_a.notna() & projected_span_b.notna()
    projected_bias.loc[
        projected_ready & (projected_span_a > projected_span_b)
    ] = "BULLISH"
    projected_bias.loc[
        projected_ready & (projected_span_a < projected_span_b)
    ] = "BEARISH"
    projected_bias.loc[
        projected_ready & (projected_span_a == projected_span_b)
    ] = "FLAT"

    alignment = pd.Series("MIXED", index=out.index, dtype="object")
    alignment.loc[~cloud_ready | tenkan.isna() | kijun.isna() | ~chikou_ready] = (
        "INSUFFICIENT_DATA"
    )
    bullish = (
        cloud_ready
        & (close > cloud_top)
        & (tenkan > kijun)
        & (close > past_close)
    )
    bearish = (
        cloud_ready
        & (close < cloud_bottom)
        & (tenkan < kijun)
        & (close < past_close)
    )
    alignment.loc[bullish.fillna(False)] = "BULLISH"
    alignment.loc[bearish.fillna(False)] = "BEARISH"
    alignment.loc[
        cloud_ready & (close >= cloud_bottom) & (close <= cloud_top)
    ] = "NEUTRAL_IN_CLOUD"

    out["ICHIMOKU_TENKAN"] = tenkan
    out["ICHIMOKU_KIJUN"] = kijun
    out["ICHIMOKU_SENKOU_A"] = visible_span_a
    out["ICHIMOKU_SENKOU_B"] = visible_span_b
    out["ICHIMOKU_CLOUD_TOP"] = cloud_top
    out["ICHIMOKU_CLOUD_BOTTOM"] = cloud_bottom
    out["ICHIMOKU_CLOUD_POSITION"] = cloud_position
    out["ICHIMOKU_PROJECTED_SENKOU_A"] = projected_span_a
    out["ICHIMOKU_PROJECTED_SENKOU_B"] = projected_span_b
    out["ICHIMOKU_PROJECTED_CLOUD_BIAS"] = projected_bias
    out["ICHIMOKU_TK_CROSS"] = tk_cross
    out["ICHIMOKU_CHIKOU_CONFIRMATION"] = chikou_confirmation
    out["ICHIMOKU_ALIGNMENT"] = alignment
    return out
