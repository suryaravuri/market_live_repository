"""Exploratory one-factor sensitivity analysis; never qualifies live strategies."""
import argparse,json,sqlite3
from pathlib import Path
import pandas as pd
from .optimization_replay import replay, STRATEGIES, MODES
from .performance_metrics import metrics
DEFAULT=dict(min_score=65,volume_threshold=1.5,atr_multiplier=1.5,reward=2.0)
def configurations():
    yield 'control', DEFAULT.copy()
    for key,values in dict(min_score=[60,70,80],volume_threshold=[1.,1.2,2.],atr_multiplier=[1.,2.,2.5],reward=[1.5,2.5,3.]).items():
        for value in values: yield f'{key}_{value}',dict(DEFAULT,**{key:value})
def main():
    p=argparse.ArgumentParser(); p.add_argument('--symbols',nargs='+',required=True); p.add_argument('--db',default='data/live/futures/futures.db'); p.add_argument('--output',default='data/live/futures/backtest/optimization'); p.add_argument('--modes',nargs='+',choices=MODES,default=list(MODES)); p.add_argument('--control-only',action='store_true'); a=p.parse_args()
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True); rows=[]
    with sqlite3.connect(Path(a.db).resolve().as_uri()+'?mode=ro',uri=True) as c:
        c.execute('BEGIN'); defs=pd.read_sql_query('SELECT * FROM contract_definitions',c); defs.ts_recv=pd.to_datetime(defs.ts_recv,utc=True); defs=defs.sort_values('ts_recv')
        aliases={r[0] for r in c.execute('SELECT DISTINCT alias FROM candles')}
        if set(a.symbols)-aliases: p.error('Unknown aliases: '+str(set(a.symbols)-aliases))
        for alias in dict.fromkeys(a.symbols):
            raw=pd.read_sql_query('SELECT * FROM candles WHERE alias=? ORDER BY ts',c,params=(alias,)); raw.ts=pd.to_datetime(raw.ts,utc=True)
            for mode in dict.fromkeys(a.modes):
                for name,params in configurations():
                    if a.control_only and name!='control': continue
                    trades,counts,blocked=replay(raw,defs[defs.symbol==alias],1,2.5,mode,params)
                    for strategy in STRATEGIES:
                        t=[x for x in trades if x['strategy']==strategy]; rs=[x['net_pnl']/(x['risk']*x['multiplier']) for x in t if x['risk']>0 and x['multiplier']>0]
                        rows.append(dict(alias=alias,mode=mode,strategy=strategy,configuration=name,**params,mean_r=sum(rs)/len(rs) if rs else None,expectancy=sum(x['net_pnl'] for x in t)/len(t) if t else None,qualification='RESEARCH_ONLY',**metrics(t,25000)))
                    print(alias,mode,name,len(trades),'trades',flush=True)
    f=pd.DataFrame(rows); tmp=out/'comparison.tmp'; f.to_csv(tmp,index=False); tmp.replace(out/'comparison.csv'); (out/'settings.json').write_text(json.dumps(dict(vars(a),commission_per_side=2.5,slippage_ticks=1,capital=25000),indent=2)); print('Completed',len(f),'comparisons')
if __name__=='__main__': main()
