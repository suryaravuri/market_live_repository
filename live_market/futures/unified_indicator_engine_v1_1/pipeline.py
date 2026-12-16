import argparse,csv,json,math
from collections import Counter
from pathlib import Path
from datetime import datetime,timezone
from .engine import Engine,PROFILES
from .reference import references,KEYS
from .precision import investigate
from ..unified_indicator_engine.validation import signal,vectors
from ..unified_indicator_engine.pipeline import ALIASES

def audit(rows,alias,policy,tick,emit):
    a,b=references(rows); engines=[Engine(p) for p in PROFILES]; counts=Counter(); metrics={}
    for row,x,y in zip(rows,a,b,strict=True):
        vals=[e.update(row,session=row['session']) for e in engines]
        for profile,v,ref in zip(PROFILES,vals,(x,y)):
            for k in KEYS:
                m=metrics.setdefault((profile,k),Counter());u,w=v.get(k),ref.get(k);u=None if u is None or math.isnan(u) else u;w=None if w is None or math.isnan(w) else w
                if (u is None)!=(w is None):m['readiness_mismatch']+=1
                elif u is not None:
                    err=float(abs(u-w));m['compared']+=1;m['mismatches']+=err>1e-8;m['max_abs_error']=max(m['max_abs_error'],err)
                    if k!='rsi' and k!='relative_volume':m['max_error_ticks']=max(m['max_error_ticks'],err/tick);m['over_half_tick']+=err>tick/2
        for k in ('bb_upper','bb_lower'):
            m=metrics.setdefault(('pandas_vs_decimal',k),Counter());u=x.get('pandas_'+k);w=x.get(k)
            if w is not None and u is not None and math.isfinite(u):
                err=float(abs(u-w));m['compared']+=1;m['mismatches']+=err>1e-8;m['max_abs_error']=max(m['max_abs_error'],err);m['max_error_ticks']=max(m['max_error_ticks'],err/tick);m['over_half_tick']+=err>tick/2
        if row.get('eligible'):
            s,t=map(signal,vals);counts[s+'->'+t]+=1
            if s!=t:emit(dict(kind='proxy',alias=alias,policy=policy,ts=row['ts'],legacy=vals[0],canonical=vals[1],signals=[s,t]))
    return metrics,counts

def historical(conn,alias,emit,step):
    from ..historical_engine.reader import candles,metadata
    from ..historical_engine.engine import stamp
    from ..contract_spec_engine.spec_registry import load
    from ..contract_spec_engine.contract_resolver import Resolver
    from ..historical_engine.quality import quality
    from ..session_calendar_engine.candle_gap_detector import Gaps
    from ..session_calendar_engine.timezone_manager import utc
    from ..session_calendar_engine_v2.schedule import resolve
    from ..session_calendar_engine_v2.policy import Policy
    from .strategy import compare
    import pandas as pd
    root=alias.split('.')[0];spec=load()[root];tick=float(spec['tick']);gaps=Gaps();resolvers={};pol={n:Policy(200,n) for n in (0,1,3,5)};buffers={n:[] for n in pol};metrics={n:{} for n in pol};signals={n:Counter() for n in pol};raw=[];strategies=Counter();total=0
    def flush(n):
        if not buffers[n]:return
        m,s=audit(buffers[n],alias,n,tick,emit);signals[n].update(s)
        for k,v in m.items():
            dest=metrics[n].setdefault(k,Counter())
            for key,val in v.items():dest[key]=max(dest[key],val) if key.startswith('max_') else dest[key]+val
        buffers[n].clear()
    for b in candles(conn,alias,stamp('2025-12-01T00:00:00+00:00'),stamp('2026-12-05T00:00:00+00:00')):
        total+=1;ident=(b['publisher_id'],b['instrument_id']);t=utc(b['ts']);day,session=resolve(root,t)
        if ident not in resolvers:defs,_=metadata(conn,*ident);resolvers[ident]=Resolver(defs)
        status=resolvers[ident].at(spec,b['ts']);missing=gaps.observe(root,t,ident);degraded=quality(b['ts'])['known_degraded']
        for n,p in pol.items():
            reasons,r=p.observe(ident,session,status,degraded,missing,[],True,False)
            if r:flush(n)
            if 'INVALID_BAR' not in r:buffers[n].append({**b,'session':str(day),'eligible':not reasons})
        if step:
            raw.append(b)
            if total%step==0:
                a,z=compare(pd.DataFrame(raw),pd.Timestamp(t)+pd.Timedelta(minutes=1))
                for x,y in zip(a,z):
                    strategies[x['strategy']+'_samples']+=1
                    if x!=y:strategies[x['strategy']+'_different']+=1;emit(dict(kind='strategy_sample',alias=alias,ts=b['ts'],legacy=x,canonical=y))
    for n in pol:flush(n)
    return dict(bars=total,policy_counts={n:dict(p.counts) for n,p in pol.items()},metrics={n:{'/'.join(k):dict(v) for k,v in m.items()} for n,m in metrics.items()},signals=signals,strategy_samples=strategies)

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--offline',action='store_true');g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);p.add_argument('--strategy-step',type=int,default=0);a=p.parse_args();
    if a.strategy_step<0:p.error('strategy step must be nonnegative')
    out=Path('logs/validation');out.mkdir(parents=True,exist_ok=True);base=out/('unified-indicator-v1_1-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));r=dict(status='INCOMPLETE',financial_backtest='BLOCKED',dataset_accepted=False,production_indicator_equivalence=False,precision={},historical={})
    with base.with_suffix('.anomalies.jsonl').open('w') as f:
        def emit(x):f.write(json.dumps(x,default=str,allow_nan=False)+'\n')
        try:
            r['precision']=investigate()
            if not a.offline:
                from database.connection_pool import get_pool,close_pool
                try:
                    with get_pool().connection() as c:
                        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
                        for alias in dict.fromkeys(a.symbols or ALIASES):r['historical'][alias]=historical(c,alias,emit,a.strategy_step);print(alias,r['historical'][alias]['bars'],flush=True)
                finally:close_pool()
            r['status']='REFERENCE_MISMATCH' if any(v.get('mismatches',0) or v.get('readiness_mismatch',0) for x in r['historical'].values() for m in x['metrics'].values() for k,v in m.items() if not k.startswith('pandas_vs_decimal/')) else 'DIAGNOSTIC_COMPLETE'
        except Exception as e:r['error']=str(e);raise
        finally:
            base.with_suffix('.json').write_text(json.dumps(r,indent=2,allow_nan=False));
            with base.with_suffix('.csv').open('w',newline='') as f2:
                w=csv.writer(f2);w.writerow(['alias','policy','profile_indicator','compared','mismatches','readiness_mismatch','max_abs_error','max_error_ticks','over_half_tick']);
                for alias,x in r['historical'].items():
                    for n,m in x['metrics'].items():
                        for k,v in m.items():w.writerow([alias,n,k]+[v.get(j,0) for j in ('compared','mismatches','readiness_mismatch','max_abs_error','max_error_ticks','over_half_tick')])
            print('Reports:',base)
if __name__=='__main__':main()
