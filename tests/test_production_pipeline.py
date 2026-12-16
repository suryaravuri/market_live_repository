import pandas as pd
from scanner.production.pipeline import process_frame
from scanner.production.forecast_engine import build_forecasts

def sample_candles(n=260):
    dates=pd.date_range("2025-01-01",periods=n,freq="B",tz="UTC")
    close=[100+i*0.12 for i in range(n)]
    return pd.DataFrame({"timestamp":dates,"open":close,"high":[x+1 for x in close],
        "low":[x-1 for x in close],"close":close,"volume":[10000+i for i in range(n)]})

def test_pipeline_uses_existing_indicator_baseline():
    result=process_frame(sample_candles())
    assert {"EMA_20","EMA_50","SMA_200","RSI_14","MACD_HISTOGRAM","ADX_14","TREND"} <= set(result.columns)
    assert len(result)==260

def test_forecast_scenarios_are_explicitly_uncalibrated():
    result=process_frame(sample_candles())
    forecasts=build_forecasts(result)
    assert [x["horizon_days"] for x in forecasts]==[1,3,5,10]
    assert all(x["probability_type"]=="HEURISTIC_NOT_CALIBRATED" for x in forecasts)
