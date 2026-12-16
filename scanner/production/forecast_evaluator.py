"""Evaluate matured daily price scenarios against subsequent candles."""
from database.db import connect, initialize
from config.settings import RAW_DIR
import pandas as pd
def evaluate_pending():
    initialize(); evaluated=[]
    with connect() as con:
        forecasts=con.execute("""SELECT f.forecast_id,f.target_direction,f.reference_price,f.target_price,f.horizon_days,
          f.calculated_at,s.symbol FROM price_target_forecasts f JOIN securities s USING(security_id)
          WHERE NOT EXISTS(SELECT 1 FROM forecast_outcomes o WHERE o.forecast_id=f.forecast_id)""").fetchall()
        for f in forecasts:
            path=RAW_DIR/f"{f['symbol']}_1d.csv"
            if not path.exists(): continue
            d=pd.read_csv(path); d.columns=[c.lower() for c in d.columns]
            ts=next((c for c in ("timestamp","datetime","date") if c in d.columns),None)
            if not ts: continue
            d[ts]=pd.to_datetime(d[ts],utc=True,errors="coerce")
            created=pd.to_datetime(f["calculated_at"],utc=True,errors="coerce")
            future=d[d[ts]>created].sort_values(ts).head(int(f["horizon_days"]))
            if len(future)<int(f["horizon_days"]): continue
            target=float(f["target_price"]); ref=float(f["reference_price"])
            up=f["target_direction"]=="UP"
            target_col="high" if up else "low"; opposite_col="low" if up else "high"
            opposite=ref-(target-ref) if up else ref+(ref-target)
            status="NEITHER_REACHED"; days=None; target_reached=0; opposing=0
            for i,(_,row) in enumerate(future.iterrows(),start=1):
                hit_target=float(row[target_col])>=target if up else float(row[target_col])<=target
                hit_opp=float(row[opposite_col])<=opposite if up else float(row[opposite_col])>=opposite
                if hit_target and hit_opp: status="BOTH_SAME_CANDLE"; days=i; target_reached=1; opposing=1; break
                if hit_target: status="TARGET_REACHED_FIRST"; days=i; target_reached=1; break
                if hit_opp: status="OPPOSING_TARGET_FIRST"; days=i; opposing=1; break
            with connect() as c:
                c.execute("INSERT INTO forecast_outcomes(forecast_id,target_reached,actual_days_to_target,opposing_level_reached,evaluation_date,outcome_status) VALUES(?,?,?,?,CURRENT_TIMESTAMP,?)",
                    (f["forecast_id"],target_reached,days,opposing,status))
            evaluated.append({"forecast_id":f["forecast_id"],"symbol":f["symbol"],"status":status})
    return evaluated
