import argparse,sqlite3,json
from pathlib import Path
import pandas as pd
from .historical_replay import evaluate,aggregate,number
from .trade_simulator import open_trade,exit_price,close_trade
from .performance_metrics import metrics
STRATEGIES=('breakout','pullback20','pullback50')

def replay(raw,defs,slip,commission):
    raw=raw.sort_values('ts').reset_index(drop=True); raw['ts']=pd.to_datetime(raw.ts,utc=True)
    if raw.ts.duplicated().any(): raise ValueError('Duplicate timestamps')
    trades=[]; counts={s:0 for s in STRATEGIES}; positions={}; pending={}; previous=None
    segments=raw[['publisher_id','instrument_id']].ne(raw[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    for _,d in raw.groupby(segments):
        frames={m:aggregate(d,m).reset_index(drop=True) for m in (1,5,15,60)}
        ends={m: f.ts+pd.Timedelta(minutes=m) for m,f in frames.items()}; positions={}; pending={}; previous=None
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
                    counts[s]+=1; pending[s]=(r,tick,mult)
        # Administrative end-of-segment liquidation, not a predictive rollover exit.
        last=d.iloc[-1]
        for s,p in positions.items(): trades.append(dict(strategy=s,**close_trade(p,last.close,'SEGMENT_END',last.ts+pd.Timedelta(minutes=1),slip,commission)))
    return trades,counts

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='data/live/futures/futures.db'); p.add_argument('--output',default='data/live/futures/backtest'); p.add_argument('--symbols',nargs='+'); p.add_argument('--capital',type=float,default=25000); p.add_argument('--commission',type=float,default=2.5); p.add_argument('--slippage',type=int,default=1); a=p.parse_args()
    if a.capital<=0 or a.commission<0 or a.slippage<0: p.error('Invalid simulation settings')
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True); alltrades=[]; rows=[]
    with sqlite3.connect(Path(a.db).resolve().as_uri()+'?mode=ro',uri=True) as c:
        c.execute('BEGIN'); defs=pd.read_sql_query('SELECT * FROM contract_definitions',c); defs['ts_recv']=pd.to_datetime(defs.ts_recv,utc=True); defs=defs.sort_values('ts_recv')
        aliases=[r[0] for r in c.execute('SELECT DISTINCT alias FROM candles ORDER BY alias')]
        for alias in aliases:
            if a.symbols and alias not in a.symbols: continue
            raw=pd.read_sql_query('SELECT * FROM candles WHERE alias=? ORDER BY ts',c,params=(alias,)); t,n=replay(raw,defs[defs.symbol==alias],a.slippage,a.commission)
            for s in STRATEGIES: rows.append(dict(alias=alias,strategy=s,confirmed_signals=n[s],**metrics([x for x in t if x['strategy']==s],a.capital)))
            alltrades.extend(dict(alias=alias,**x) for x in t); print(alias,len(raw),'candles;',len(t),'closed trades',flush=True)
    pd.DataFrame(rows).to_csv(out/'performance.csv',index=False); pd.DataFrame(alltrades,columns=['alias','strategy','direction','entry','stop','target','risk','multiplier','tick','entry_time','signal_time','exit','exit_time','reason','gross_pnl','net_pnl']).to_csv(out/'trades.csv',index=False)
    with sqlite3.connect(out/'backtest.db') as c:
        pd.read_csv(out/'performance.csv').to_sql('performance',c,if_exists='replace',index=False); pd.read_csv(out/'trades.csv').to_sql('trades',c,if_exists='replace',index=False)
    (out/'settings.json').write_text(json.dumps(vars(a),indent=2)); print('Completed:',len(rows),'strategy combinations;',len(alltrades),'trades')
if __name__=='__main__': main()
