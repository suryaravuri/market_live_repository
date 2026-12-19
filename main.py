import argparse, json
from dotenv import load_dotenv
from config.settings import TIMEFRAMES
from database.db import initialize, seed_demo_symbols, enabled_securities, connect
from scanner.production.pipeline import run_local_scan
from scanner.production.alpaca_provider import AlpacaProvider
from scanner.production.options_engine import AlpacaOptions
from reports.report_manager import create_reports

def main():
    load_dotenv()
    p=argparse.ArgumentParser(description="StockScanner: multi-timeframe analysis, Ichimoku, Fibonacci, forecasts, options research and reports")
    p.add_argument("--symbols",nargs="+",default=None)
    p.add_argument("--timeframes",nargs="+",default=TIMEFRAMES)
    p.add_argument("--seed-demo",action="store_true")
    p.add_argument("--sync-universe",action="store_true",help="Sync Alpaca-supported active US-equity securities into the master table; does not enable scanning")
    p.add_argument("--download",action="store_true",help="Download bars from Alpaca before scanning")
    p.add_argument("--months",type=int,default=6)
    p.add_argument("--options",action="store_true",help="Fetch and rank option candidates (requires suitable Alpaca options entitlement)")
    p.add_argument("--run-type",default="MANUAL")
    p.add_argument("--evaluate-forecasts",action="store_true",help="Evaluate prior forecasts against newly downloaded daily candles")
    args=p.parse_args()
    initialize()
    if args.sync_universe:
        try:
            count=AlpacaProvider().sync_us_equity_universe()
            print(f"Imported/updated {count} active Alpaca-supported US-equity securities. None were automatically enabled for scanning.")
        except Exception as exc:
            print(f"UNIVERSE SYNC FAILED: {type(exc).__name__}: {exc}")
            raise SystemExit(1)
    if args.seed_demo: seed_demo_symbols()
    symbols=[s.upper() for s in args.symbols] if args.symbols else enabled_securities()
    if not symbols:
        print("Watchlist is empty. Run: python main.py --seed-demo")
        return
    if args.download:
        try:
            provider=AlpacaProvider()
        except Exception as exc:
            provider=None
            print(f"DOWNLOAD DISABLED: {type(exc).__name__}: {exc}")
        for sym in symbols if provider else []:
            for tf in args.timeframes:
                try:
                    path,count=provider.download_bars(sym,tf,args.months)
                    print(f"Downloaded {sym} {tf}: {count} candles -> {path}")
                except Exception as exc:
                    print(f"DOWNLOAD WARNING {sym} {tf}: {type(exc).__name__}: {exc}")
    if args.evaluate_forecasts:
        from scanner.production.forecast_evaluator import evaluate_pending
        print("FORECAST OUTCOMES:",json.dumps(evaluate_pending(),indent=2))
    result=run_local_scan(symbols,args.timeframes,args.run_type)
    if args.options:
        try:
            options=AlpacaOptions()
        except Exception as exc:
            print(f"OPTIONS DISABLED: {type(exc).__name__}: {exc}")
            options=None
        for sym in symbols if options else []:
            with connect() as con:
                row=con.execute("SELECT security_id FROM securities WHERE symbol=?",(sym,)).fetchone()
                sid=row["security_id"]
            from config.settings import INDICATORS_DIR
            daily_path=INDICATORS_DIR/f"{sym}_1d_indicators.csv"
            if not daily_path.exists(): continue
            import pandas as pd
            daily=pd.read_csv(daily_path)
            if daily.empty: continue
            last=daily.iloc[-1]; direction="UP" if last.get("TREND")=="Bullish" else "DOWN" if last.get("TREND")=="Bearish" else "SIDEWAYS"
            if direction=="SIDEWAYS": print(f"OPTIONS SKIPPED {sym}: no directional daily trend"); continue
            try:
                candidates=options.analyze(sym,float(last["close"]),direction,sid,result["run_id"])
                print(f"OPTIONS {sym}: {len(candidates)} {direction} candidates")
            except Exception as exc: print(f"OPTIONS WARNING {sym}: {type(exc).__name__}: {exc}")
    print(json.dumps(result,indent=2,default=str))
    report=create_reports(symbols,result["run_id"])
    print("REPORTS:",json.dumps(report,indent=2))
    if result["errors"]: raise SystemExit(1)
if __name__=="__main__": main()
