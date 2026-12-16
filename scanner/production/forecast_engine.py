import pandas as pd
MODEL_VERSION="heuristic-scenario-v1"
def build_forecasts(indicator_frame, horizons=(1,3,5,10)):
    """Transparent ATR scenarios; probabilities are heuristics, not calibrated forecasts."""
    if indicator_frame.empty: return []
    r=indicator_frame.iloc[-1]; px=float(r["close"])
    bull=float(r.get("BULLISH_SCORE",0) or 0); bear=float(r.get("BEARISH_SCORE",0) or 0)
    adx=float(r.get("ADX_14",0) or 0); macd=float(r.get("MACD_HISTOGRAM",0) or 0)
    score=max(-1,min(1,(bull-bear)/4 + (0.10 if macd>0 else -0.10)))
    confidence=min(0.75,max(0.50,0.50+abs(score)*0.20+min(adx,40)/400))
    direction="UP" if score>0.12 else "DOWN" if score< -0.12 else "SIDEWAYS"
    atr=(indicator_frame["high"]-indicator_frame["low"]).tail(14).mean()
    atr=float(atr) if pd.notna(atr) and atr>0 else px*0.02
    out=[]
    for h in horizons:
        distance=atr*(h**0.5)
        target=px+distance if direction=="UP" else max(0.01,px-distance) if direction=="DOWN" else px
        out.append({"direction":direction,"method":"ATR scenario","reference_price":px,
          "target_price":round(target,4),"horizon_days":h,
          "probability":round(confidence if direction!="SIDEWAYS" else 0.50,3),
          "expected_days":h,"model_version":MODEL_VERSION,
          "probability_type":"HEURISTIC_NOT_CALIBRATED"})
    return out
