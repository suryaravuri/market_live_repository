import argparse,csv,json
from collections import Counter
from pathlib import Path
from datetime import datetime,timezone
import pandas as pd
from .replay import audit
from ..unified_indicator_engine.pipeline import ALIASES

def historical(c,alias,expected,emit,step):
    from ..historical_engine.reader import candles,metadata
    from ..historical_engine.engine import stamp
    from ..contract_spec_engine.spec_registry import load
    from ..contract_spec_engine.contract_resolver import Resolver
    from ..historical_engine.quality import quality
    from ..session_calendar_engine.candle_gap_detector import Gaps
    from ..session_calendar_engine.timezone_manager import utc
    from ..session_calendar_engine_v2.schedule import resolve
    from ..session_calendar_engine_v2.policy import Policy
    root=alias.split('.')[0];spec=load()[root];gaps=Gaps();resolvers={};pol={n:Policy(200,n) for n in (0,1,3,5)};buffers={n:[] for n in pol};counts={n:Counter() for n in pol};total=0
    def flush(n):
        if buffers[n] and any(r['eligible'] for r in buffers[n]):counts[n].update(audit(buffers[n],alias,n,float(spec['tick']),float(spec['multiplier']),expected,emit,step))
        buffers[n].clear()
    for b in candles(c,alias,stamp('2025-12-01T00:00:00+00:00'),stamp('2026-12-05T00:00:00+00:00')):
        total+=1;ident=(b['publisher_id'],b['instrument_id']);t=utc(b['ts']);day,session=resolve(root,t)
        if ident not in resolvers:defs,_=metadata(c,*ident);resolvers[ident]=Resolver(defs)
        status=resolvers[ident].at(spec,b['ts']);missing=gaps.observe(root,t,ident);degraded=quality(b['ts'])['known_degraded']
        for n,p in pol.items():
            reasons,resets=p.observe(ident,session,status,degraded,missing,[],True,False)
            if resets:flush(n)
            if 'INVALID_BAR' not in resets:buffers[n].append({**b,'session':str(day),'eligible':not reasons})
    for n in pol:flush(n)
    return dict(bars=total,policy_counts={n:dict(p.counts) for n,p in pol.items()},comparisons={n:dict(v) for n,v in counts.items()})

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);p.add_argument('--step',type=int,default=100);a=p.parse_args()
    if a.step<1:p.error('positive step required')
    targets=json.loads(Path(__file__).with_name('targets.json').read_text());expected={(x['alias'],x['policy'],pd.Timestamp(x['ts']).isoformat()):x for x in targets};assert len(expected)==46
    out=Path('logs/validation');out.mkdir(parents=True,exist_ok=True);base=out/('strategy-equivalence-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));r=dict(status='INCOMPLETE',financial_backtest='BLOCKED',dataset_accepted=False,production_equivalence=False,step=a.step,historical={})
    with base.with_suffix('.anomalies.jsonl').open('w') as f:
        def emit(x):f.write(json.dumps(x,allow_nan=False,default=str)+'\n')
        try:
            from database.connection_pool import get_pool,close_pool
            try:
                with get_pool().connection() as c:
                    c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
                    for alias in dict.fromkeys(a.symbols or ALIASES):
                        r['historical'][alias]=historical(c,alias,expected,emit,a.step);print(alias,r['historical'][alias]['bars'],flush=True)
            finally:close_pool()
            r['targets_expected']=sum(k[0] in r['historical'] for k in expected);r['targets_seen']=sum(v.get('expected_seen',0) for x in r['historical'].values() for v in x['comparisons'].values());r['targets_matched']=sum(v.get('expected_match',0) for x in r['historical'].values() for v in x['comparisons'].values());r['status']='DIAGNOSTIC_COMPLETE' if r['targets_expected']==r['targets_seen']==r['targets_matched'] and all(x['bars'] and all(x['comparisons'][n].get('eligible',0)==v['eligible'] for n,v in x['policy_counts'].items()) for x in r['historical'].values()) else 'REGRESSION_MISMATCH'
        except Exception as e:r['error']=str(e);raise
        finally:
            base.with_suffix('.json').write_text(json.dumps(r,indent=2,allow_nan=False))
            with base.with_suffix('.csv').open('w',newline='') as f2:
                w=csv.writer(f2);w.writerow(['alias','policy','metric','count'])
                for alias,x in r['historical'].items():
                    for n,v in x['comparisons'].items():
                        for k,count in v.items():w.writerow([alias,n,k,count])
            print('Reports:',base)
if __name__=='__main__':main()
