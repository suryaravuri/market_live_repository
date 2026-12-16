"""Exact segment cache and deferred strategy materialization; V1 rules unchanged."""
import json, types
from collections import OrderedDict, Counter
import pandas as pd
from ..strategy_equivalence_engine import replay as v1
from ..strategy_equivalence_engine import pipeline as old

class Cache:
    def __init__(self, limit=50000):
        self.limit=limit; self.items=OrderedDict(); self.rows=0; self.hits=0; self.misses=0
    def prepare(self, rows):
        # Eligibility affects sampling, not aggregation. Exact serialized key, no hash collision.
        key=json.dumps([{k:v for k,v in r.items() if k!='eligible'} for r in rows],sort_keys=True,default=str,allow_nan=False)
        if key in self.items:
            self.hits+=1; self.items.move_to_end(key); return self.items[key][1]
        self.misses+=1; data=v1.prepare(rows)
        if len(rows)<=self.limit:
            while self.items and (self.rows+len(rows)>self.limit or len(self.items)>=8):
                _,(n,_)=self.items.popitem(last=False);self.rows-=n
            self.items[key]=(len(rows),data);self.rows+=len(rows)
        return data

def audit(rows,alias,policy,tick,mult,expected,emit,step=1,cache=None):
    data=cache.prepare(rows) if cache is not None else v1.prepare(rows)
    counts=Counter(); raw=pd.DataFrame(rows[:1]);raw['ts']=pd.to_datetime(raw.ts,utc=True)
    # 1-minute frame contains exactly one row per observed minute under V1 assumptions.
    one=data['pandas'][1]
    if len(one)!=len(rows) or not one.ts.equals(pd.Series(pd.to_datetime([r['ts'] for r in rows],utc=True))):
        return v1.audit(rows,alias,policy,tick,mult,expected,emit,step)
    keys=['ema20','ema50','rsi','macd','macd_signal']
    proxies={p:[v1.signal(v1.clean(dict(zip(keys,x)))) for x in data[p][1].reindex(columns=keys).itertuples(index=False,name=None)] for p in v1.PROFILES}
    cutoffs=one.end
    positions={m:data['pandas'][m].end.searchsorted(cutoffs,side='right') for m in v1.FRAMES}
    for i,row in enumerate(rows):
        if not row['eligible']:continue
        counts['eligible']+=1; proxy=[proxies[p][i] for p in v1.PROFILES]
        key=(alias,policy,pd.Timestamp(row['ts']).isoformat());target=expected.get(key)
        different=proxy[0]!=proxy[1]
        if i%step and not target and not different:continue
        cutoff=cutoffs.iloc[i]
        views={p:{m:d.iloc[max(0,int(positions[m][i])-2):int(positions[m][i])] for m,d in fs.items()} for p,fs in data.items()}
        if different or target:
            vals={p:v1.clean(v[1].iloc[-1].to_dict()) for p,v in views.items()}
            counts['proxy_different']+=different;counts['expected_seen']+=target is not None
            counts['expected_match']+=target is not None and proxy==target['signals']
            emit(dict(kind='proxy',alias=alias,policy=policy,ts=row['ts'],signals=proxy,expected=target,values=vals))
        results={p:v1.decision(raw,v,cutoff,tick,mult) for p,v in views.items()};counts['evaluated']+=1
        for p in v1.PROFILES:
            for m in v1.FRAMES:
                if views[p][m].empty:continue
                a=v1.clean(views['pandas'][m].iloc[-1].to_dict());b=v1.clean(views[p][m].iloc[-1].to_dict())
                diff={k:[a.get(k),b.get(k)] for k in v1.KEYS if (a.get(k) is None)!=(b.get(k) is None) or (a.get(k) is not None and b.get(k) is not None and abs(a[k]-b[k])>1e-8)}
                if diff:counts[f'numeric/{p}/{m}']+=1;emit(dict(kind='numeric',alias=alias,policy=policy,ts=row['ts'],profile=p,minutes=m,values=diff))
            for s in v1.STRATEGIES:
                a,b=results['pandas'][s],results[p][s];counts[f'compared/{p}/{s}']+=1
                if a!=b:counts[f'different/{p}/{s}']+=1;emit(dict(kind='strategy',alias=alias,policy=policy,ts=row['ts'],profile=p,strategy=s,production=a,alternative=b))
        if target:emit(dict(kind='target_strategy',alias=alias,policy=policy,ts=row['ts'],results=results))
    return counts

def historical(c,alias,expected,emit,step,cache):
    # Reuse exact V1 policy loop with isolated globals, no monkeypatch of production module.
    f=types.FunctionType(old.historical.__code__,{**old.historical.__globals__,'audit':lambda *a: audit(*a,cache=cache)},old.historical.__name__)
    return f(c,alias,expected,emit,step)
