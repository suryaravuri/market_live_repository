"""Diagnostic replay. No orders, fills or P&L."""
import types, math, json, hashlib
from collections import Counter
import pandas as pd
from ..futures_trade_signals import evaluate
from ..futures_analysis import analyze
from ..unified_indicator_engine_v1_1.engine import Engine, PROFILES
from ..unified_indicator_engine.validation import signal
MODES=('pandas',*PROFILES)
FRAMES=(1,5,15,60)
STRATEGIES=('breakout','pullback20','pullback50')
KEYS='ema9 ema20 ema50 ema200 rsi atr macd macd_signal support resistance relative_volume bb_upper bb_lower session_vwap'.split()
def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(v) for v in x]
    if hasattr(x,'item'):return clean(x.item())
    if isinstance(x,float) and not math.isfinite(x):return None
    if isinstance(x,pd.Timestamp):return x.isoformat()
    return x

def frames(rows,m):
    d=pd.DataFrame(rows);d['ts']=pd.to_datetime(d.ts,utc=True);d['bucket']=d.ts.dt.floor(f'{m}min')
    # UTC alignment equals Chicago hour/minute alignment for these durations.
    # Only fully observed buckets; no synthetic minutes or partial buckets.
    d['pv']=(d.high+d.low+d.close)/3*d.volume
    g=d.groupby('session',sort=False);d['session_vwap']=g.pv.cumsum()/g.volume.cumsum().replace(0,float('nan'))
    b=d.groupby(['session','bucket'],sort=False).agg(ts=('ts','first'),last=('ts','last'),n=('ts','size'),publisher_id=('publisher_id','first'),instrument_id=('instrument_id','first'),open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),session_vwap=('session_vwap','last')).reset_index()
    b=b[(b.n==m)&(b.ts==b.bucket)&(b['last']==b.bucket+pd.Timedelta(minutes=m-1))].copy();b['end']=b.bucket+pd.Timedelta(minutes=m)
    return b.reset_index(drop=True)

def prepare(rows):
    out={p:{} for p in MODES}
    for m in FRAMES:
        b=frames(rows,m);out['pandas'][m]=analyze(b)
        for p in PROFILES:
            d=b.copy();e=Engine(p);v=[e.update(r,session=r['session']) for r in d.to_dict('records')]
            if v:
                for k in v[0]:d[k]=[x[k] for x in v]
            out[p][m]=d
    return out

def decision(raw,views,cutoff,tick,mult):
    f=types.FunctionType(evaluate.__code__,{**evaluate.__globals__,'completed':lambda raw,m,cutoff:views[m]},evaluate.__name__,evaluate.__defaults__)
    return {s:clean(f(raw,cutoff,tick,mult,s)) for s in STRATEGIES}

def checkpoint(rows):
    p=json.dumps(rows,sort_keys=True,allow_nan=False,default=str);return {'version':1,'payload':p,'sha256':hashlib.sha256(p.encode()).hexdigest()}
def restore(c):
    if c['version']!=1 or hashlib.sha256(c['payload'].encode()).hexdigest()!=c['sha256']:raise ValueError('checkpoint integrity')
    return json.loads(c['payload'])

def audit(rows,alias,policy,tick,mult,expected,emit,step=1):
    data=prepare(rows);counts=Counter();positions={m:0 for m in FRAMES};raw=pd.DataFrame(rows[:1]);raw['ts']=pd.to_datetime(raw.ts,utc=True)
    for i,row in enumerate(rows):
        if not row['eligible']:continue
        cutoff=pd.Timestamp(row['ts'])+pd.Timedelta(minutes=1)
        for m in FRAMES:
            d=data['pandas'][m];positions[m]=int(d.end.searchsorted(cutoff,side='right'))
        views={p:{m:d.iloc[max(0,positions[m]-2):positions[m]] for m,d in fs.items()} for p,fs in data.items()}
        key=(alias,policy,pd.Timestamp(row['ts']).isoformat());target=expected.get(key)
        vals={p:clean(v[1].iloc[-1].to_dict()) for p,v in views.items()}
        proxy=[signal(vals[p]) for p in PROFILES];counts['eligible']+=1
        if proxy[0]!=proxy[1] or target:
            counts['proxy_different']+=proxy[0]!=proxy[1];counts['expected_seen']+=target is not None
            counts['expected_match']+=target is not None and proxy==target['signals']
            emit(dict(kind='proxy',alias=alias,policy=policy,ts=row['ts'],signals=proxy,expected=target,values=vals))
        if i%step and not target and proxy[0]==proxy[1]:continue
        results={p:decision(raw,v,cutoff,tick,mult) for p,v in views.items()};counts['evaluated']+=1
        for p in PROFILES:
            for m in FRAMES:
                if views[p][m].empty:continue
                a=clean(views['pandas'][m].iloc[-1].to_dict());b=clean(views[p][m].iloc[-1].to_dict());diff={k:[a.get(k),b.get(k)] for k in KEYS if (a.get(k) is None)!=(b.get(k) is None) or (a.get(k) is not None and b.get(k) is not None and abs(a[k]-b[k])>1e-8)}
                if diff:counts[f'numeric/{p}/{m}']+=1;emit(dict(kind='numeric',alias=alias,policy=policy,ts=row['ts'],profile=p,minutes=m,values=diff))
            for s in STRATEGIES:
                a,b=results['pandas'][s],results[p][s];counts[f'compared/{p}/{s}']+=1
                if a!=b:counts[f'different/{p}/{s}']+=1;emit(dict(kind='strategy',alias=alias,policy=policy,ts=row['ts'],profile=p,strategy=s,production=a,alternative=b))
        if target:emit(dict(kind='target_strategy',alias=alias,policy=policy,ts=row['ts'],results=results))
    return counts
