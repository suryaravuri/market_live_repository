import argparse,sqlite3,json
from pathlib import Path
import pandas as pd
from .optimization_signals import evaluate,aggregate,number
from .trade_simulator import open_trade,exit_price,close_trade
from .performance_metrics import metrics
STRATEGIES=('breakout','pullback20','pullback50')

from .market_regime import classify,allowed
from .regime_config import MODES

def replay(raw,defs,slip,commission,mode,params):
    raw=raw.sort_values('ts').reset_index(drop=True); raw['ts']=pd.to_datetime(raw.ts,utc=True)
    if raw.ts.duplicated().any(): raise ValueError('Duplicate timestamps')
    blocked={s:0 for s in STRATEGIES}; trades=[]; counts={s:0 for s in STRATEGIES}; positions={}; pending={}; previous=None
    segments=raw[['publisher_id','instrument_id']].ne(raw[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    for _,d in raw.groupby(segments):
        frames={m:aggregate(d,m).reset_index(drop=True) for m in (1,5,15,60)}
        regimes=classify(frames[15]); ends={m: f.ts+pd.Timedelta(minutes=m) for m,f in frames.items()}; positions={}; pending={}; previous=None
        for b in d.itertuples(index=False):
            cutoff=b.ts+pd.Timedelta(minutes=1)
            # Only definitions received by the signal time may supply contract specifications.
            for s in STRATEGIES:
                q=pending.pop(s,None)
                if q and b.ts==pd.Timestamp(q[0]['signal_time']): 
                    positions[s]=open_trade(q[0],b,q[1],q[2],slip)
                    pos=positions[s]; pos["target"]=pos["entry"]+pos["direction"]*__import__("math").ceil(params["reward"]*pos["risk"]/pos["tick"]-1e-8)*pos["tick"]
                if s in positions:
                    p=positions[s]; ex=exit_price(p,b)
                    if ex: trades.append(dict(strategy=s,**close_trade(p,*ex,cutoff,slip,commission))); del positions[s]
            prepared={m:f.iloc[max(0,int(ends[m].searchsorted(cutoff,side='right'))-2):int(ends[m].searchsorted(cutoff,side='right'))] for m,f in frames.items()}
            if any(len(f)<2 for f in prepared.values()): continue
            meta=defs[(defs.publisher_id==b.publisher_id)&(defs.instrument_id==b.instrument_id)&(defs.ts_recv<=cutoff)]
            if meta.empty: continue
            row=meta.iloc[-1]; tick=number(row.min_price_increment); mult=number(row.unit_of_measure_qty)
            if not tick or not mult or tick<=0 or mult<=0: continue
            for s in STRATEGIES:
                if s in positions: continue
                r=evaluate(None,cutoff,tick,mult,s,prepared=prepared,**params)
                if r['signal'].endswith(('BUY','SELL')) and r['entry'] is not None:
                    idx=int(ends[15].searchsorted(cutoff,side='right'))-1
                    regime=regimes.iloc[idx] if idx>=0 else None
                    direction=1 if r['signal'].endswith('BUY') else -1
                    if allowed(mode,direction,regime):
                        counts[s]+=1; pending[s]=(r,tick,mult)
                    else: blocked[s]+=1
        # Administrative end-of-segment liquidation, not a predictive rollover exit.
        last=d.iloc[-1]
        for s,p in positions.items(): trades.append(dict(strategy=s,**close_trade(p,last.close,'SEGMENT_END',last.ts+pd.Timedelta(minutes=1),slip,commission)))
    return trades,counts,blocked

