"""Offline evidence review; never authorizes financial replay."""
import argparse,csv,json,hashlib,math
from pathlib import Path
from datetime import datetime,date,timezone
from . import __path__
ROOT=Path(__path__[0]); REPO=ROOT/'repository'
ALIASES='ES.c.0 MES.c.0 NQ.c.0 MNQ.c.0 YM.c.0 MYM.c.0 RTY.c.0 M2K.c.0 GC.n.0 MGC.v.0 SI.n.0 SIL.n.0 CL.c.0 MCL.c.0 NG.c.0 MNG.c.0'.split()
GATES='historical_regular_hours holiday_hours spec_effective_dates oi_reporting settlement_reporting gap_evidence boundary_evidence production_indicator_equivalence'.split()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def coverage(intervals,start,end):
    cursor=date.fromisoformat(start); stop=date.fromisoformat(end)
    if cursor>=stop:return False
    for a,b in sorted((date.fromisoformat(a),date.fromisoformat(b)) for a,b in intervals):
        if a>=b or a>cursor:return False
        cursor=max(cursor,b)
    return cursor>=stop

def compare():
    import pandas as pd
    from ..futures_analysis import analyze
    from ..historical_certification_engine.indicators import Indicators
    import inspect
    source=Path(inspect.getfile(analyze)); result={'source_sha256':digest(source),'cases':{}}
    for name in ('flat','rising','oscillating','gap','rollover'):
        rows=[]; vals=[]; engine=Indicators()
        for i in range(420):
            if name=='rollover' and i==210:engine=Indicators()
            c=100 if name=='flat' else 100+i*.1 if name=='rising' else 100+math.sin(i*.17)*3+i*.02
            rows.append(dict(ts=pd.Timestamp('2026-01-05',tz='UTC')+pd.Timedelta(minutes=i+(3 if name=='gap' and i>=210 else 0)),publisher_id=1,instrument_id=2 if name=='rollover' and i>=210 else 1,close=c,high=c+1,low=c-1,volume=1))
            v=engine.update(c+1,c-1,c); vals.append({**{'ema'+str(n):v['ema'][n] for n in (9,20,50,200)},'rsi':v['rsi'],'atr':v['atr'],'macd':v['macd'],'macd_signal':v['signal']})
        prod=analyze(pd.DataFrame(rows)).reset_index(drop=True); ref=pd.DataFrame(vals); metrics={}
        for col in ref:
            x,y=prod[col],ref[col]; both=x.notna()&y.notna(); delta=(x[both]-y[both]).abs(); metrics[col]={'compared':int(both.sum()),'readiness_mismatch':int((x.isna()!=y.isna()).sum()),'max_abs_error':float(delta.max()) if len(delta) else None,'mismatches':int((delta>1e-8).sum())}
        result['cases'][name]=metrics
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--compare-indicators',action='store_true');p.add_argument('--all',action='store_true');a=p.parse_args()
    manifest=json.loads((REPO/'manifest.json').read_text()); integrity={k:digest(REPO/k)==v for k,v in manifest.items()}; rows=[dict(alias=s,gate=g,status='UNRESOLVED') for s in ALIASES for g in GATES]; result=dict(status='EVIDENCE_REVIEW_ONLY',financial_backtest='BLOCKED',dataset_accepted=False,integrity=integrity,requirements=rows,boundaries=json.loads((REPO/'boundary.json').read_text()),sources={k:json.loads((REPO/(k+'.json')).read_text()) for k in ('cme_calendar','databento_ohlcv')})
    if a.compare_indicators or a.all:
        try:result['indicator_comparison']=compare()
        except Exception as e:result['indicator_comparison_error']=str(e)
    out=Path('logs/validation');out.mkdir(parents=True,exist_ok=True); base=out/('historical-evidence-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));base.with_suffix('.json').write_text(json.dumps(result,indent=2,allow_nan=False));
    with base.with_suffix('.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['alias','gate','status']);w.writeheader();w.writerows(rows)
    print('BLOCKED; reports:',base)
if __name__=='__main__':main()
