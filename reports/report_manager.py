from pathlib import Path
import pandas as pd
from config.settings import INDICATORS_DIR, REPORTS_DIR
from database.db import connect
def create_reports(symbols, run_id):
    REPORTS_DIR.mkdir(parents=True,exist_ok=True)
    stamp=pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    rows=[]
    for sym in symbols:
        for tf in ("1w","1d","1h","30m","15m","5m"):
            p=INDICATORS_DIR/f"{sym}_{tf}_indicators.csv"
            if p.exists():
                d=pd.read_csv(p)
                if not d.empty:
                    r=d.iloc[-1].to_dict()
                    rows.append({"symbol":sym,"timeframe":tf,"timestamp":r.get("timestamp"),"close":r.get("close"),
                        "trend":r.get("TREND"),"strength":r.get("TREND_STRENGTH"),"RSI_14":r.get("RSI_14"),
                        "ADX_14":r.get("ADX_14"),"RVOL_20":r.get("RVOL_20"),"bullish_score":r.get("BULLISH_SCORE"),
                        "bearish_score":r.get("BEARISH_SCORE")})
    summary=pd.DataFrame(rows,columns=["symbol","timeframe","timestamp","close","trend","strength","RSI_14","ADX_14","RVOL_20","bullish_score","bearish_score"])
    with connect() as con:
        forecasts=pd.read_sql_query("SELECT f.*,s.symbol FROM price_target_forecasts f JOIN securities s USING(security_id) WHERE run_id=?",con,params=(run_id,))
        options=pd.read_sql_query("SELECT o.*,s.symbol FROM options_analysis_history o JOIN securities s USING(security_id) WHERE run_id=?",con,params=(run_id,))
    consolidated=REPORTS_DIR/f"StockScanner_run_{run_id}_{stamp}.xlsx"
    with pd.ExcelWriter(consolidated,engine="openpyxl") as w:
        summary.to_excel(w,index=False,sheet_name="Stock Summary")
        forecasts.to_excel(w,index=False,sheet_name="Forecast Scenarios")
        options.to_excel(w,index=False,sheet_name="Options Candidates")
    individual=[]
    for sym in symbols:
        path=REPORTS_DIR/f"{sym}_{stamp}.xlsx"
        with pd.ExcelWriter(path,engine="openpyxl") as w:
            summary[summary.symbol==sym].to_excel(w,index=False,sheet_name="Timeframes")
            forecasts[forecasts.symbol==sym].to_excel(w,index=False,sheet_name="Forecasts")
            options[options.symbol==sym].to_excel(w,index=False,sheet_name="Options")
            fibonacci_levels[fibonacci_levels.SYMBOL==sym].to_excel(
                w,index=False,sheet_name="Fibonacci Levels"
            )
        individual.append(str(path))
    return {"consolidated":str(consolidated),"individual":individual}
