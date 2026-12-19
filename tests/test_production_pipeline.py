import pandas as pd

from scanner.production.pipeline import process_frame


def sample_candles(n=260):
    dates = pd.date_range("2025-01-01", periods=n, freq="B", tz="UTC")
    close = [100 + i * 0.12 for i in range(n)]
    return pd.DataFrame({
        "timestamp": dates,
        "open": close,
        "high": [x + 1 for x in close],
        "low": [x - 1 for x in close],
        "close": close,
        "volume": [10000 + i for i in range(n)],
    })


def test_pipeline_uses_existing_indicator_baseline():
    result = process_frame(sample_candles())
    expected = {
        "EMA_20",
        "EMA_50",
        "SMA_200",
        "RSI_14",
        "MACD_HISTOGRAM",
        "ADX_14",
        "TREND",
    }
    assert expected <= set(result.columns)
    assert len(result) == 260


def test_pipeline_adds_ichimoku_cloud_fields():
    result = process_frame(sample_candles())
    expected = {
        "ICHIMOKU_TENKAN",
        "ICHIMOKU_KIJUN",
        "ICHIMOKU_SENKOU_A",
        "ICHIMOKU_SENKOU_B",
        "ICHIMOKU_CLOUD_POSITION",
        "ICHIMOKU_PROJECTED_CLOUD_BIAS",
        "ICHIMOKU_TK_CROSS",
        "ICHIMOKU_CHIKOU_CONFIRMATION",
        "ICHIMOKU_ALIGNMENT",
    }
    assert expected <= set(result.columns)
    assert result.iloc[-1]["ICHIMOKU_ALIGNMENT"] in {
        "BULLISH", "BEARISH", "MIXED", "NEUTRAL_IN_CLOUD", "INSUFFICIENT_DATA"
    }


def test_forecast_scenarios_are_explicitly_uncalibrated():
    from scanner.production.forecast_engine import build_forecasts

    result = process_frame(sample_candles())
    forecasts = build_forecasts(result)
    assert [x["horizon_days"] for x in forecasts] == [1, 3, 5, 10]
    assert all(
        x["probability_type"] == "HEURISTIC_NOT_CALIBRATED"
        for x in forecasts
    )
