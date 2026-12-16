"""Readiness diagnostics; never changes evaluator or authorizes orders."""
import types, math
from collections import Counter
import pandas as pd
from ..strategy_equivalence_engine_v1_1.fast import Cache, old, v1
from ..futures_trade_signals import completed
from ..futures_signals import number, signals
LEGACY='legacy-ewm-v1'
PROFILES=('pandas',LEGACY)
FIELDS=('entry','stop','target','target1','target3','risk_per_contract')
CONFIRMED={'BUY','SELL','STRONG BUY','STRONG SELL'}

def qualified(r):
    if r['signal'] not in CONFIRMED or r['coverage']!=100:return False
    v=[number(r.get(k)) for k in FIELDS]
    if None in v:return False
    e,s,t,t1,t3,risk=v; direction=1 if 'BUY' in r['signal'] else -1
    return risk>0 and direction*(e-s)>0 and 0<direction*(t1-e)<direction*(t-e)<direction*(t3-e)

def record(c,p,s,r):
    k=f'{p}/{s}/';c[k+'evaluated']+=1;c[k+'ready']+=r['coverage']==100;c[k+'actionable']+=bool(r['actionable']);c[k+'confirmed']+=r['signal'] in CONFIRMED;c[k+'qualified']+=qualified(r);c[k+'signal/'+r['signal']]+=1;c[k+'reason/'+r['reason']]+=1
    for name,ok in r['checks'].items():c[k+'check_failed/'+name]+=not ok

def views_at(data,cutoff):
    return {p:{m:d.iloc[max(0,(n:=int(d.end.searchsorted(cutoff,side='right')))-2):n] for m,d in data[p].items()} for p in PROFILES}

def audit(rows,alias,policy,tick,mult,expected,emit,step,cache,aggregation_step):
    c=Counter();data=cache.prepare(rows);raw=pd.DataFrame(rows);raw['ts']=pd.to_datetime(raw.ts,utc=True)
    if not raw.ts.is_monotonic_increasing or raw.ts.duplicated().any():raise ValueError('invalid segment timestamps')
    if any(raw.ts!=raw.ts.dt.floor('min')):raise ValueError('unaligned minute')
    if len(raw[['publisher_id','instrument_id']].drop_duplicates())!=1:raise ValueError('mixed contract segment')
    for m,d in data['pandas'].items():
        if not ((d.n==m)&(d.ts==d.bucket)&(d['last']==d.end-pd.Timedelta(minutes=1))).all():raise ValueError('incomplete bucket')
        c[f'completed/{m}']+=len(d)
    for i,row in enumerate(rows):
        if not row['eligible']:continue
        c['eligible']+=1
        target=(alias,policy,pd.Timestamp(row['ts']).isoformat()) in expected
        if i%step and not target:continue
        cutoff=raw.ts.iloc[i]+pd.Timedelta(minutes=1);views=views_at(data,cutoff);c['evaluated']+=1;c['target_evaluated']+=target
        for p,fs in views.items():
            for m,d in fs.items():
                k=f'{p}/frame/{m}/';c[k+'observed']+=1
                if d.empty:c[k+'missing']+=1;continue
                r=d.iloc[-1];assert r.end<=cutoff
                c[k+'present']+=1;c[k+'stale']+=cutoff-r.end>pd.Timedelta(minutes=m)
                c[k+'trend_ready']+=signals(r)[0]!='Unavailable'
                for field in v1.KEYS:c[k+'missing/'+field]+=number(r.get(field)) is None
        results={p:v1.decision(raw.iloc[:1],fs,cutoff,tick,mult) for p,fs in views.items()}
        for s in v1.STRATEGIES:
            a,b=(results[p][s] for p in PROFILES)
            for p,r in zip(PROFILES,(a,b)):record(c,p,s,r)
            k='compare/'+s+'/';c[k+'total']+=1;c[k+'both_ready']+=a['coverage']==b['coverage']==100;c[k+'both_qualified']+=qualified(a) and qualified(b);c[k+'both_actionable']+=a['actionable'] and b['actionable']
            diff={name:[x,y] for name,x,y in [('ready',a['coverage']==100,b['coverage']==100),('qualified',qualified(a),qualified(b)),('actionable',a['actionable'],b['actionable']),('signal',a['signal'],b['signal']),*[(f,a.get(f),b.get(f)) for f in FIELDS]] if x!=y}
            for name in diff:c[k+'different/'+name]+=1
            if a!=b:c[k+'different/full']+=1;emit(dict(kind='strategy',alias=alias,policy=policy,ts=row['ts'],strategy=s,differences=diff,pandas=a,legacy=b))
        # Bounded expensive production-prefix comparison: actual production completed(), same segment only.
        if aggregation_step and (c['evaluated']==1 or c['evaluated']%aggregation_step==0 or target):
            for m in v1.FRAMES:
                prod=completed(raw.iloc[:i+1],m,cutoff);ref=views['pandas'][m];c[f'aggregation/{m}/compared']+=1
                fields=('ts','open','high','low','close','volume','publisher_id','instrument_id','session_vwap',*v1.KEYS)
                a=v1.clean(prod.iloc[-1].to_dict()) if not prod.empty else {};b=v1.clean(ref.iloc[-1].to_dict()) if not ref.empty else {}
                diff={f:[a.get(f),b.get(f)] for f in fields if a.get(f)!=b.get(f) and not (isinstance(a.get(f),(int,float)) and isinstance(b.get(f),(int,float)) and math.isclose(a[f],b[f],abs_tol=1e-8,rel_tol=0))}
                if diff or bool(a)!=bool(b):c[f'aggregation/{m}/different']+=1;emit(dict(kind='aggregation',alias=alias,policy=policy,ts=row['ts'],minutes=m,differences=diff))
    return c

def historical(conn,alias,expected,emit,step,cache,aggregation_step):
    f=types.FunctionType(old.historical.__code__,{**old.historical.__globals__,'audit':lambda *a:audit(*a,cache=cache,aggregation_step=aggregation_step)},old.historical.__name__)
    return f(conn,alias,expected,emit,step)
