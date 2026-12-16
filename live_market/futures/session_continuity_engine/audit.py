"""Isolated research profiles; no new candles, orders or certified closures."""
import hashlib,json,types
from pathlib import Path
from collections import Counter
from functools import lru_cache
import pandas as pd
from ..aggregation_contract_engine.audit import v1,old,Cache,validate
from ..production_aggregation_engine.audit import diff
from ..strategy_readiness_engine.audit import record,qualified
from ..session_calendar_engine_v2.schedule import resolve
from ..unified_indicator_engine_v1_1.engine import Engine
from ..futures_signals import signals

PROFILES=('retain','reset','provisional','evidence')
@lru_cache(maxsize=1)
def registry():
    root=Path(__file__).parent.parent/'historical_evidence_engine'/'repository'
    manifest=json.loads((root/'manifest.json').read_text())
    for name,h in manifest.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError('evidence integrity: '+name)
    # Existing repository contains holiday windows and current vendor semantics,
    # not verified product-specific historical closure intervals.
    return dict(hashes=manifest,verified_closure_intervals=[],historical_verified=False)

@lru_cache(maxsize=65536)
def schedule(root,t):return resolve(root,t.to_pydatetime())[1]

def classify(root,start,end,observed):
    counts=Counter()
    for t in pd.date_range(start,end,freq='min',inclusive='left'):
        status=schedule(root,t)
        if t in observed:counts['OBSERVED_IN_REJECTED_BUCKET']+=1
        else:counts[status]+=1
    if counts and set(counts)=={'PROVISIONAL_CLOSED'}:reason='PROVISIONAL_CLOSURE'
    elif counts['UNKNOWN_SCHEDULE']:reason='UNKNOWN_SCHEDULE'
    elif counts['PROVISIONAL_OPEN']:reason='UNRESOLVED_OPEN_GAP'
    else:reason='REJECTED_OR_MIXED_BUCKET'
    return reason,counts

def recalculate(b,root,m,observed,c,emit):
    engines={p:Engine('legacy-ewm-v1') for p in PROFILES};out={p:[] for p in PROFILES};ages=Counter();previous=None
    for r in b.to_dict('records'):
        reason='INITIAL';counts={};ident=(r['publisher_id'],r['instrument_id'])
        if previous is not None:
            if ident!=previous[1]:reason='ROLLOVER'
            elif r['ts']<previous[0]:raise ValueError('overlapping buckets')
            elif r['ts']==previous[0]:reason='CONTIGUOUS'
            else:reason,counts=classify(root,previous[0],r['ts'],observed)
        c['transition/'+reason]+=1
        for k,n in counts.items():c['missing/'+k]+=n
        if reason not in ('INITIAL','CONTIGUOUS'):emit(dict(kind='transition',minutes=m,ts=r['ts'],reason=reason,slots=dict(counts)))
        for p,e in engines.items():
            reset=reason in ('INITIAL','ROLLOVER') or (reason!='CONTIGUOUS' and (p in ('reset','evidence') or (p=='provisional' and reason!='PROVISIONAL_CLOSURE')))
            if reset:ages[p]=0;c[p+'/reset/'+reason]+=1
            elif reason!='CONTIGUOUS':c[p+'/retained/'+reason]+=1
            ages[p]+=1
            # Preserve minute-derived session VWAP; only indicator state changes.
            x={**r,**e.update(r,session=r['session'],resets=(reason,) if reset else ()), 'warmup_rows':ages[p]}
            out[p].append(x);c[p+'/rows']+=1
            for n in (20,50,200):c[p+f'/ema{n}_ready_rows']+=x['ema'+str(n)] is not None
            c[p+'/trend_ready_rows']+=signals(x)[0]!='Unavailable'
        previous=(r['end'],ident)
    result={p:pd.DataFrame(rs) if rs else b.copy() for p,rs in out.items()}
    for d in result.values():
        for k in (*v1.KEYS,'ema12','ema26','macd_histogram','bb_middle','vwap'):
            if k in d:d[k]=pd.to_numeric(d[k],errors='raise').astype(float)
    return result

def audit(rows,alias,policy,tick,mult,expected,emit,step,cache,aggregation_step):
    registry();raw=pd.DataFrame(rows);raw.ts=pd.to_datetime(raw.ts,utc=True);validate(raw)
    c=Counter(eligible=sum(bool(r['eligible']) for r in rows),segments=1);observed=set(raw.ts);data={p:{} for p in PROFILES}
    for m in v1.FRAMES:
        b=v1.frames(rows,m);q=Counter();fs=recalculate(b,alias.split('.')[0],m,observed,q,lambda x:emit(v1.clean(dict(x,alias=alias,policy=policy))))
        for k,n in q.items():c[f'frame/{m}/'+k]+=int(n)
        for p,d in fs.items():data[p][m]=d;c[f'frame/{m}/{p}/segment_ema50_possible']+=bool(len(d) and d.ema50.notna().any())
    # Sample union of mature candidates across profiles, plus segment end.
    eligible=[i for i,r in enumerate(rows) if r['eligible']];cutoffs=raw.ts+pd.Timedelta(minutes=1);selected=set()
    for p,fs in data.items():
        mature=pd.Series(True,index=raw.index)
        for m,d in fs.items():
            pos=d.end.searchsorted(cutoffs,side='right');ready=(d.ema50.notna().to_numpy() if len(d) else [])
            mature &= pd.Series([bool(n and ready[n-1]) for n in pos],index=raw.index)
        candidates=[i for i in eligible if mature.iloc[i]];c[p+'/mature_candidates']+=len(candidates)
        if aggregation_step:selected.update(candidates[::aggregation_step])
    if aggregation_step and eligible:selected.add(eligible[-1])
    for i in sorted(selected):
        cut=cutoffs.iloc[i];c['strategy_sampled']+=1;results={}
        for p,fs in data.items():
            views={}
            for m,d in fs.items():
                n=int(d.end.searchsorted(cut,side='right'));views[m]=d.iloc[max(0,n-2):n];k=f'sample/{p}/{m}/';c[k+'total']+=1;c[k+'absent']+=n==0
                if n:
                    r=d.iloc[n-1];c[k+'ema50_missing']+=pd.isna(r.ema50);c[k+'stale']+=cut-r.end>pd.Timedelta(minutes=m);c[k+'trend_ready']+=signals(r)[0]!='Unavailable'
            results[p]=v1.decision(raw.iloc[:1],views,cut,tick,mult)
            for s,r in results[p].items():record(c,p,s,r)
        for p in PROFILES[1:]:
            for s in v1.STRATEGIES:
                a,b=results['retain'][s],results[p][s];k=f'compare/{p}/{s}/';c[k+'total']+=1;c[k+'both_ready']+=a['coverage']==b['coverage']==100;c[k+'both_qualified']+=qualified(a) and qualified(b);c[k+'signal_difference']+=a['signal']!=b['signal'];c[k+'different']+=a!=b
                if a!=b:emit(dict(kind='strategy',alias=alias,policy=policy,ts=rows[i]['ts'],profile=p,strategy=s,retain=a,alternative=b))
    return c

def historical(conn,alias,expected,emit,step,cache,aggregation_step):
    f=types.FunctionType(old.historical.__code__,{**old.historical.__globals__,'audit':lambda *a:audit(*a,cache=cache,aggregation_step=aggregation_step)},old.historical.__name__)
    return f(conn,alias,expected,emit,step)
