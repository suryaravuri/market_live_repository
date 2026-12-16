import argparse,sqlite3,json
from pathlib import Path
import pandas as pd
from .historical_replay import evaluate,aggregate,number
from .trade_simulator import open_trade,exit_price,close_trade
from .performance_metrics import metrics
STRATEGIES=('breakout','pullback20','pullback50')

from .market_regime import classify,allowed
from .regime_config import MODES

def replay(raw,defs,slip,commission,mode):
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
                if q and b.ts==pd.Timestamp(q[0]['signal_time']): positions[s]=open_trade(q[0],b,q[1],q[2],slip)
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
                r=evaluate(None,cutoff,tick,mult,s,prepared=prepared)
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


def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='data/live/futures/futures.db'); p.add_argument('--output',default='data/live/futures/backtest/regimes'); p.add_argument('--symbols',nargs='+'); p.add_argument('--capital',type=float,default=25000); p.add_argument('--commission',type=float,default=2.5); p.add_argument('--slippage',type=int,default=1); a=p.parse_args()
    if a.capital<=0 or a.commission<0 or a.slippage<0: p.error('Invalid settings')
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True); rows=[]; trades=[]; snapshots=[]
    with sqlite3.connect(Path(a.db).resolve().as_uri()+'?mode=ro',uri=True) as c:
        c.execute('BEGIN'); defs=pd.read_sql_query('SELECT * FROM contract_definitions',c); defs['ts_recv']=pd.to_datetime(defs.ts_recv,utc=True); defs=defs.sort_values('ts_recv')
        aliases=[r[0] for r in c.execute('SELECT DISTINCT alias FROM candles ORDER BY alias')]
        for alias in aliases:
            if a.symbols and alias not in a.symbols: continue
            raw=pd.read_sql_query('SELECT * FROM candles WHERE alias=? ORDER BY ts',c,params=(alias,)); raw.ts=pd.to_datetime(raw.ts,utc=True)
            seg=raw[['publisher_id','instrument_id']].ne(raw[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum(); latest=raw[seg==seg.iloc[-1]]; cutoff=latest.ts.max()+pd.Timedelta(minutes=1)
            for m in (5,15,60):
                f=aggregate(latest,m); f=f[f.ts+pd.Timedelta(minutes=m)<=cutoff]
                if not f.empty:
                    r=classify(f).iloc[-1]; snapshots.append(dict(alias=alias,minutes=m,bar_end=r.ts+pd.Timedelta(minutes=m),instrument_id=r.instrument_id,regime=r.regime,volatility=r.volatility,adx=r.adx,plus_di=r.plus_di,minus_di=r.minus_di,atr_percentile=r.atr_percentile,ema20_slope=r.ema20_slope,ema50_slope=r.ema50_slope,ema_separation=r.ema_separation,bandwidth=r.bandwidth))
            for mode in MODES:
                t,n,b=replay(raw,defs[defs.symbol==alias],a.slippage,a.commission,mode)
                for s in STRATEGIES:
                    subset=[x for x in t if x['strategy']==s]; rs=[x['net_pnl']/(x['risk']*x['multiplier']) for x in subset if x['risk']>0 and x['multiplier']>0]
                    rows.append(dict(alias=alias,strategy=s,mode=mode,confirmed_signals=n[s],blocked_signals=b[s],mean_r=sum(rs)/len(rs) if rs else None,expectancy=sum(x['net_pnl'] for x in subset)/len(subset) if subset else None,**metrics(subset,a.capital)))
                trades.extend(dict(alias=alias,mode=mode,**x) for x in t); print(alias,mode,len(t),'trades',flush=True)
    pd.DataFrame(rows).to_csv(out/'comparison.csv',index=False); pd.DataFrame(snapshots).to_csv(out/'regimes.csv',index=False); pd.DataFrame(trades,columns=['alias','mode','strategy','direction','entry','stop','target','risk','multiplier','tick','entry_time','signal_time','exit','exit_time','reason','gross_pnl','net_pnl']).to_csv(out/'trades.csv',index=False)
    (out/'settings.json').write_text(json.dumps(vars(a),indent=2)); print('Completed',len(rows),'comparisons;',len(trades),'trades')
if __name__=='__main__': main()
