import argparse,json,csv
from pathlib import Path
from datetime import datetime,timezone
from .validation import compare,vectors
from .engine import Engine,PROFILES
ALIASES='ES.c.0 MES.c.0 NQ.c.0 MNQ.c.0 YM.c.0 MYM.c.0 RTY.c.0 M2K.c.0 GC.n.0 MGC.v.0 SI.n.0 SIL.n.0 CL.c.0 MCL.c.0 NG.c.0 MNG.c.0'.split()
def historical(alias,conn):
    from ..historical_engine.reader import candles,metadata
    from ..historical_engine.engine import stamp
    from ..contract_spec_engine.spec_registry import load
    from ..contract_spec_engine.contract_resolver import Resolver
    from ..historical_engine.quality import quality
    from ..session_calendar_engine.candle_gap_detector import Gaps
    from ..session_calendar_engine.timezone_manager import utc
    from ..session_calendar_engine_v2.schedule import resolve
    from ..session_calendar_engine_v2.policy import Policy
    from .validation import Metrics,KEYS,CORE,legacy,canonical,signal
    from collections import Counter
    root=alias.split('.')[0];spec=load()[root];gaps=Gaps();resolvers={};pol={n:Policy(200,n) for n in (0,1,3,5)};eng={n:[Engine(p) for p in PROFILES] for n in pol};impact={n:Counter() for n in pol};resets={n:Counter() for n in pol};rows=[];total=0;m=Metrics();q=Metrics();d=Metrics()
    # Full observed-bar reference comparison per contiguous contract segment.
    def flush():
        if not rows:return
        from .engine import batch
        for a,b,x,y in zip(batch(rows,PROFILES[0]),batch(rows,PROFILES[1]),legacy(rows),canonical(rows),strict=True):m.add(a,x,KEYS);q.add(b,y,CORE);d.add(a,b,CORE)
        rows.clear()
    for b in candles(conn,alias,stamp('2025-12-01T00:00:00+00:00'),stamp('2026-12-05T00:00:00+00:00')):
        ident=(b['publisher_id'],b['instrument_id']);t=utc(b['ts']);day,session=resolve(root,t)
        if rows and ident!=(rows[-1]['publisher_id'],rows[-1]['instrument_id']):flush()
        b={**b,'session':str(day)};rows.append(b);total+=1
        if ident not in resolvers:defs,_=metadata(conn,*ident);resolvers[ident]=Resolver(defs)
        status=resolvers[ident].at(spec,b['ts']);missing=gaps.observe(root,t,ident);degraded=quality(b['ts'])['known_degraded']
        for n,p in pol.items():
            reasons,r=p.observe(ident,session,status,degraded,missing,[],True,False);resets[n].update(r);a,z=[e.update(b,session=str(day),resets=r) for e in eng[n]]
            if not reasons:impact[n][signal(a)+'->'+signal(z)]+=1
    flush();return dict(bars=total,legacy=dict(m.data),canonical=dict(q.data),cross_profile=dict(d.data),legacy_pass=m.passed(),canonical_pass=q.passed(),policy_proxy=impact,policy_resets=resets,policy_counts={n:dict(p.counts) for n,p in pol.items()})
def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--offline',action='store_true');g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);a=p.parse_args();out=Path('logs/validation');out.mkdir(parents=True,exist_ok=True);base=out/('unified-indicator-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));r=dict(status='INCOMPLETE',financial_backtest='BLOCKED',dataset_accepted=False,production_indicator_equivalence=False,offline={},historical={})
    try:
        for name in ('flat','rising','falling','oscillating','gap','rollover'):r['offline'][name]=compare(list(vectors(name)))
        if not a.offline:
            from database.connection_pool import get_pool,close_pool
            try:
                with get_pool().connection() as c:
                    c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
                    for alias in dict.fromkeys(a.symbols or ALIASES):r['historical'][alias]=historical(alias,c);print(alias,r['historical'][alias]['bars'],flush=True)
            finally:close_pool()
        r['status']='DIAGNOSTIC_COMPLETE' if all(x['legacy_pass'] and x['canonical_pass'] for group in ('offline','historical') for x in r[group].values()) else 'REFERENCE_MISMATCH'
    except Exception as e:r['error']=str(e);raise
    finally:
        base.with_suffix('.json').write_text(json.dumps(r,indent=2,allow_nan=False));
        with base.with_suffix('.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['scope','case','profile','indicator','compared','mismatches','readiness_mismatch','max_abs_error']);w.writerows([scope,name,profile,k,m['compared'],m['mismatches'],m['readiness_mismatch'],m['max_abs_error']] for scope in ('offline','historical') for name,x in r[scope].items() for profile in ('legacy','canonical','cross_profile') for k,m in x[profile].items())
        print('Reports:',base)
    if r['status']!='DIAGNOSTIC_COMPLETE':raise SystemExit(1)
if __name__=='__main__':main()
