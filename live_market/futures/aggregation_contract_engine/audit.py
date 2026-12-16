"""Research only. No inferred candles or certified missing-minute evidence."""
import types
from collections import Counter
import numpy as np
import pandas as pd
from ..production_aggregation_engine.audit import validate, bucket_evidence, diff, completed, v1, old, Cache
from ..strategy_readiness_engine.audit import qualified, record, views_at
from ..futures_analysis import analyze
from ..futures_signals import signals
from ..unified_indicator_engine_v1_1.engine import Engine

BASE=('ts','publisher_id','instrument_id','open','high','low','close','volume','session_vwap')

def sequence(d,m):
    out={}
    for r in d.to_dict("records"):
        key=pd.Timestamp(r["ts"]).floor(f"{m}min")
        if key in out:raise ValueError("duplicate scheduled bucket")
        out[key]=v1.clean(r)
    return out

def compare_sequences(a,b,m,c,emit):
    a,b=sequence(a,m),sequence(b,m)
    for key in sorted(a.keys()|b.keys()):
        x,y=a.get(key,{}),b.get(key,{})
        delta=diff(x,y,BASE)
        c['union']+=1;c['production_only']+=not y;c['strict_only']+=not x;c['shared']+=bool(x and y);c['different']+=bool(delta)
        if delta:emit(dict(kind='sequence',bucket=key.isoformat(),differences=delta))

def identical(d,c):
    # Same observed OHLCV input for both indicator implementations.
    e=Engine('legacy-ewm-v1'); ref=analyze(d)
    for r in ref.to_dict('records'):
        x=v1.clean(r); y=v1.clean(e.update(r,session=r.get('session')))
        for k in v1.KEYS:
            if k=='session_vwap':continue # separate minute-derived VWAP contract
            c['compared/'+k]+=1
            if diff(x,y,(k,)):c['different/'+k]+=1
            if (x.get(k) is None)!=(y.get(k) is None):c['readiness_difference/'+k]+=1

def audit(rows,alias,policy,tick,mult,expected,emit,step,cache,aggregation_step):
    raw=pd.DataFrame(rows);raw.ts=pd.to_datetime(raw.ts,utc=True);validate(raw)
    cutoff=raw.ts.iloc[-1]+pd.Timedelta(minutes=1);data=cache.prepare(rows);c=Counter(eligible=sum(bool(r['eligible']) for r in rows),segments=1)
    pv=(raw.high+raw.low+raw.close)/3*raw.volume; raw["session_vwap"]=pv.groupby(raw.session).cumsum()/raw.volume.groupby(raw.session).cumsum().replace(0,float("nan"))
    def add(prefix,counts):
        for k,n in counts.items():c[prefix+k]+=int(n)
    for m in v1.FRAMES:
        strict=data['pandas'][m];prod=completed(raw,m,cutoff);k=f'frame/{m}/'
        counts=raw.groupby(raw.ts.dt.floor(f'{m}min')).size();c[k+'observed']=len(counts);c[k+'strict']=len(strict);c[k+'production']=len(prod);c[k+'evidence_aware']=len(strict)
        c[k+'elapsed']=int((counts.index+pd.Timedelta(minutes=m)<=cutoff).sum());c[k+'full_coverage']=int((counts==m).sum())
        for start,n in counts[counts<m].items():
            if n!=m:
                ev=bucket_evidence(raw,m,start,cutoff,alias.split('.')[0]);add(k+'missing/',ev['missing']);c[k+'unverified_partial']+=1;emit(dict(kind='coverage',alias=alias,policy=policy,minutes=m,elapsed=start+pd.Timedelta(minutes=m)<=cutoff,evidence=ev))
        q=Counter();compare_sequences(prod,strict,m,q,lambda x:emit(dict(x,alias=alias,policy=policy,minutes=m)));add(k+'sequence/',q)
        for name,d in [('production',prod),('strict',strict)]:
            q=Counter();identical(d,q);add(k+name+'/identical/',q)
        # Retention experiment: existing strict history vs resetting at each absent bucket.
        # Never crosses the existing policy segment or contract boundary.
        if len(strict):
            groups=strict.ts.diff().ne(pd.Timedelta(minutes=m)).cumsum();sizes=strict.groupby(groups).size()
            c[k+'retained_rows']=len(strict);c[k+'sum_segment_longest_contiguous_rows']=int(sizes.max());c[k+'retain_ema50_possible']=int(len(strict)>=50);c[k+'reset_ema50_possible']=int(sizes.max()>=50)
            c[k+'retain_ema50_ready_rows']=max(0,len(strict)-49);c[k+'reset_ema50_ready_rows']=sum(max(0,int(n)-49) for n in sizes)
    # Mature sample: first eligible cutoff with >=50 strict rows in every timeframe,
    # then every aggregation_step eligible observations; also last eligible cutoff.
    eligible=[i for i,r in enumerate(rows) if r['eligible']]; mature=[]
    if all(len(data['pandas'][m])>=50 for m in v1.FRAMES):
        threshold=max(data['pandas'][m].end.iloc[49] for m in v1.FRAMES)
        mature=[i for i in eligible if raw.ts.iloc[i]+pd.Timedelta(minutes=1)>=threshold]
    c['mature_candidates']=len(mature)
    selected=set(mature[::aggregation_step]) if aggregation_step else set()
    if aggregation_step and eligible:selected.add(eligible[-1])
    for i in sorted(selected):
        cut=raw.ts.iloc[i]+pd.Timedelta(minutes=1);views=views_at(data,cut);pv={m:completed(raw.iloc[:i+1],m,cut).iloc[-2:] for m in v1.FRAMES};c['strategy_sampled']+=1;c['strategy_mature_sampled']+=i in mature
        results={p:v1.decision(raw.iloc[:1],fs,cut,tick,mult) for p,fs in [('production',pv),('strict',views['pandas']),('legacy',views['legacy-ewm-v1']),('evidence_aware',views['pandas'])]}
        for p,rs in results.items():
            for s,r in rs.items():record(c,p,s,r)
        for s in v1.STRATEGIES:
            a,b=results['production'][s],results['strict'][s];c['compare/'+s+'/both_ready']+=a['coverage']==b['coverage']==100;c['compare/'+s+'/both_qualified']+=qualified(a) and qualified(b)
            if a!=b:emit(dict(kind='strategy',alias=alias,policy=policy,ts=rows[i]['ts'],strategy=s,production=a,strict=b));c['compare/'+s+'/different']+=1
    return c

def historical(conn,alias,expected,emit,step,cache,aggregation_step):
    f=types.FunctionType(old.historical.__code__,{**old.historical.__globals__,'audit':lambda *a:audit(*a,cache=cache,aggregation_step=aggregation_step)},old.historical.__name__)
    return f(conn,alias,expected,emit,step)
