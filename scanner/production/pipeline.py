from config.settings import RAW_DIR, INDICATORS_DIR, TIMEFRAMES, FORECASTS_DIR
from database.db import connect, initialize
from scanner import indicators as calc
from .forecast_engine import build_forecasts
from .structure_engine import build_structure
from .ichimoku_engine import add_ichimoku_columns
from .fibonacci_engine import (
    attach_fibonacci_summary,
    build_fibonacci_snapshot,
    write_fibonacci_levels,
)
import pandas as pd

def process_frame(df):
    df=df.copy(); df.columns=[c.lower() for c in df.columns]
    if "timestamp" not in df.columns:
        for c in ("datetime","date","time"):
            if c in df.columns: df=df.rename(columns={c:"timestamp"}); break
    required={"open","high","low","close","volume"}
    missing=required-set(df.columns)
    if missing: raise ValueError(f"Missing candle columns: {sorted(missing)}")
    df["timestamp"]=pd.to_datetime(df["timestamp"],utc=True,errors="coerce")
    df=df.dropna(subset=["timestamp"]).sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    for c in required: df[c]=pd.to_numeric(df[c],errors="coerce")
    df=df.dropna(subset=list(required))
    if df.empty: raise ValueError("No valid candles")
    if (df[["open","high","low","close"]] <= 0).any().any():
        raise ValueError("Non-positive OHLC values detected")
    if (df["high"] < df["low"]).any():
        raise ValueError("High is below low")
    if ((df["open"] > df["high"]) | (df["open"] < df["low"]) |
        (df["close"] > df["high"]) | (df["close"] < df["low"])).any():
        raise ValueError("Open/close must be within each candle high/low")
    out=calc.calculate_moving_averages(df)
    out=calc.calculate_rsi(out); out=calc.calculate_macd(out); out=calc.calculate_adx(out)
    out=calc.calculate_volume_indicators(out); out=calc.detect_trend(out)
    out=add_ichimoku_columns(out)
    return out

def run_local_scan(symbols, timeframes=TIMEFRAMES, run_type="MANUAL"):
    initialize(); INDICATORS_DIR.mkdir(parents=True,exist_ok=True); FORECASTS_DIR.mkdir(parents=True,exist_ok=True)
    with connect() as con:
        cur=con.execute("INSERT INTO scanner_runs(run_type,status) VALUES(?, 'RUNNING')",(run_type,))
        run_id=cur.lastrowid
    results=[]; errors=[]; processed=set()
    for symbol in symbols:
        with connect() as con:
            con.execute("INSERT OR IGNORE INTO securities(symbol) VALUES(?)",(symbol.upper(),))
            sid=con.execute("SELECT security_id FROM securities WHERE symbol=?",(symbol.upper(),)).fetchone()[0]
            con.execute("INSERT OR IGNORE INTO scanner_watchlist(security_id,scan_enabled) VALUES(?,1)",(sid,))
        trend_map={}
        for tf in timeframes:
            source=RAW_DIR/f"{symbol}_{tf}.csv"
            if not source.exists(): continue
            try:
                df=process_frame(pd.read_csv(source))
                build_structure(df,symbol,tf)
                fibonacci=build_fibonacci_snapshot(df,symbol,tf)
                df=attach_fibonacci_summary(df,fibonacci["summary"])
                write_fibonacci_levels(fibonacci,symbol,tf)
                out=INDICATORS_DIR/f"{symbol}_{tf}_indicators.csv"; df.to_csv(out,index=False)
                latest=df.iloc[-1]; trend_map[tf]=str(latest["TREND"])
                trend_dir={"Bullish":"UP","Bearish":"DOWN","Sideways":"SIDEWAYS"}.get(str(latest["TREND"]),"MIXED")
                with connect() as con:
                    con.execute("INSERT INTO stock_trend_history(run_id,security_id,timeframe,trend_direction,trend_strength,model_version) VALUES(?,?,?,?,?,?)",
                        (run_id,sid,tf,trend_dir,str(latest.get("TREND_STRENGTH","")),"frozen-indicators-v1"))
                if tf=="1d":
                    for f in build_forecasts(df):
                        with connect() as con:
                            con.execute("INSERT INTO price_target_forecasts(run_id,security_id,target_direction,target_method,reference_price,target_price,horizon_days,probability,expected_days,model_version,probability_type,calculated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                (run_id,sid,f["direction"],f["method"],f["reference_price"],f["target_price"],f["horizon_days"],f["probability"],f["expected_days"],f["model_version"],f["probability_type"],str(latest["timestamp"])))
                results.append({
                    "symbol":symbol,
                    "timeframe":tf,
                    "trend":latest["TREND"],
                    "close":latest["close"],
                    "rows":len(df),
                    "ichimoku_alignment":latest.get("ICHIMOKU_ALIGNMENT"),
                    "ichimoku_cloud_position":latest.get("ICHIMOKU_CLOUD_POSITION"),
                    "ichimoku_tk_cross":latest.get("ICHIMOKU_TK_CROSS"),
                    "fibonacci_setup":fibonacci["summary"]["FIBONACCI_SETUP"],
                    "fibonacci_nearest_ratio":fibonacci["summary"]["NEAREST_RETRACEMENT_RATIO"],
                    "fibonacci_nearest_level":fibonacci["summary"]["NEAREST_RETRACEMENT_PRICE"],
                    "fibonacci_next_extension":fibonacci["summary"]["NEXT_EXTENSION_PRICE"],
                    "technical_confluence":latest.get("TECHNICAL_CONFLUENCE"),
                })
                processed.add(symbol)
            except Exception as exc: errors.append(f"{symbol} {tf}: {type(exc).__name__}: {exc}")
        if trend_map:
            summary=calc.generate_trend_summary(symbol,trend_map)
            overall=summary.get("OVERALL_TREND","Mixed / Neutral")
            overall_dir="UP" if overall=="Bullish" else "DOWN" if overall=="Bearish" else "MIXED"
            with connect() as con:
                con.execute("INSERT INTO stock_trend_history(run_id,security_id,timeframe,trend_direction,trend_strength,tas,model_version) VALUES(?,?,?,?,?,?,?)",
                    (run_id,sid,"MULTI",overall_dir,str(summary.get("OVERALL_TREND_STRENGTH","")),summary.get("TAS_SCORE"),"frozen-multitimeframe-v1"))
            results.append({"symbol":symbol,"timeframe":"SUMMARY","trend":overall,"close":None,"rows":None})
    status="COMPLETED" if processed and not errors else ("PARTIAL" if processed else "FAILED")
    with connect() as con:
        con.execute("UPDATE scanner_runs SET end_time=CURRENT_TIMESTAMP,securities_processed=?,status=?,error_summary=? WHERE run_id=?",
                    (len(processed),status," | ".join(errors)[:4000],run_id))
    return {"run_id":run_id,"status":status,"results":results,"errors":errors}
