"""Diagnostic aggregation, session-local state; never authorize trading."""
from collections import Counter
from datetime import timedelta
import hashlib,json
import pandas as pd
from ..historical_data_reconciliation_engine.audit import utc,START,END,index,fingerprint,BLOCKED
from ..session_calendar_engine_v2.schedule import resolve
from ..historical_evidence_certification_engine_v2.registry import missing_class
from ..session_continuity_engine.audit import registry
from ..aggregation_contract_engine.audit import identical
from ..production_aggregation_engine.audit import diff,validate
from ..strategy_readiness_engine.audit import record,v1
from ..futures_trade_signals import completed
from ..futures_analysis import analyze
from ..contract_spec_engine.spec_registry import load
POLICIES=('strict','observed_event','evidence_aware','production')
FRAMES=(1,5,15,60)

def encode(x):return json.dumps(v1.clean(x),sort_keys=True,separators=(',',':'),allow_nan=False,default=str)

def buckets(raw,m,root,lo,hi):
    out=[]
    for start,g in raw.groupby(raw.ts.dt.floor(f'{m}min'),sort=True):
        end=start+pd.Timedelta(minutes=m)
        if start<lo or end>hi:continue
        slots=pd.date_range(start,end,freq='min',inclusive='left'); observed=set(g.ts)
        statuses=[resolve(root,t.to_pydatetime()) for t in slots]
        if len({s[0] for s in statuses})!=1:continue
        missing=Counter(missing_class(s[1]) for t,s in zip(slots,statuses) if t not in observed)
        suspect=sum(s[1]!='PROVISIONAL_OPEN' for t,s in zip(slots,statuses) if t in observed)
        out.append(dict(ts=start,end=end,last=g.ts.iloc[-1],session=g.session.iloc[0],publisher_id=int(g.publisher_id.iloc[0]),instrument_id=int(g.instrument_id.iloc[0]),open=float(g.open.iloc[0]),high=float(g.high.max()),low=float(g.low.min()),close=float(g.close.iloc[-1]),volume=int(g.volume.sum()),session_vwap=float(g.session_vwap.iloc[-1]),expected=m,observed=len(g),missing=dict(missing),coverage=len(g)/m,suspect_observed=suspect,diagnostic_only=True))
    return out

def audit(rows,alias,emit,step=100):
    registry();root=alias.split('.')[0];spec=load()[root];c=Counter(); hashes={(p,m):hashlib.sha256() for p in POLICIES for m in FRAMES};raw=pd.DataFrame(rows)
    raw.ts=pd.to_datetime(raw.ts,utc=True);raw=raw.sort_values('ts').reset_index(drop=True)
    if raw.ts.duplicated().any():raise ValueError('duplicate minute')
    raw['session']=[str(resolve(root,t.to_pydatetime())[0]) for t in raw.ts]
    seg=raw[['session','publisher_id','instrument_id']].ne(raw[['session','publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    groups=list(raw.groupby(seg,sort=False));c['input_rows']=len(raw);c['segments']=len(groups)
    for j,(_,g) in enumerate(groups):
        validate(g);g=g.copy();pv=(g.high+g.low+g.close)/3*g.volume;g['session_vwap']=pv.cumsum()/g.volume.cumsum().replace(0,float('nan'))
        # Conservative observed boundaries: never infer which contract owns a missing boundary minute.
        lo=g.ts.iloc[0];hi=g.ts.iloc[-1]+pd.Timedelta(minutes=1);views={p:{} for p in POLICIES}
        for m in FRAMES:
            bs=buckets(g,m,root,lo,hi); k=f'{m}/';c[k+'candidate_buckets']+=len(bs)
            for b in bs:
                c[k+'expected_slots']+=m;c[k+'observed_slots']+=b['observed'];c[k+'suspect_observed']+=b['suspect_observed']
                for reason,n in b['missing'].items():c[k+'missing/'+reason]+=n
                if b['missing'] or b['suspect_observed']:emit(dict(kind='coverage',minutes=m,**b))
            strict=[b for b in bs if b['observed']==m];evidence=[b for b in strict if not b['suspect_observed']]
            prod=completed(g,m,hi).copy()
            if len(prod):prod['end']=prod.ts+pd.Timedelta(minutes=m)
            else:prod['end']=pd.Series(dtype='datetime64[ns, UTC]')
            for p,items in [('strict',strict),('observed_event',bs),('evidence_aware',evidence),('production',prod.to_dict('records'))]:
                d=pd.DataFrame(items) if items else pd.DataFrame(columns=['ts','end','publisher_id','instrument_id']);d=analyze(d);views[p][m]=d
                c[k+p+'/rows']+=len(d)
                for r in items:hashes[p,m].update((encode(r)+'\n').encode())
                if len(d):
                    q=Counter();identical(d,q)
                    for key,n in q.items():c[k+p+'/indicator/'+key]+=n
                    c[k+p+'/ema50_ready']+=int(d.ema50.notna().sum())
            base={b['ts']:b for b in strict}
            for p in POLICIES[1:]:
                other={pd.Timestamp(r['ts']).floor(f'{m}min'):r for r in views[p][m].to_dict('records')}
                for t in base.keys()|other.keys():
                    a,b=base.get(t),other.get(t);prefix=k+p+'/vs_strict/';c[prefix+'union']+=1
                    if a is None or b is None:c[prefix+('extra' if a is None else 'missing')]+=1
                    else:
                        delta=diff(v1.clean(a),v1.clean(b),('open','high','low','close','volume','publisher_id','instrument_id'));c[prefix+'modified']+=bool(delta)
                        if delta:emit(dict(kind='aggregate_difference',policy=p,minutes=m,ts=t,differences=delta))
        for i in sorted(set(range(0,len(g),step))|{len(g)-1}):
            cut=g.ts.iloc[i]+pd.Timedelta(minutes=1);results={}
            for p in POLICIES:
                fs={}
                for m,d in views[p].items():
                    n=int(d.end.searchsorted(cut,side='right')) if len(d) else 0;fs[m]=d.iloc[max(0,n-2):n]
                results[p]=v1.decision(g.iloc[:1],fs,cut,float(spec['tick']),float(spec['multiplier']))
                for s,r in results[p].items():
                    if r['actionable']:raise ValueError('unexpected actionable strategy')
                    record(c,'strategy/'+p,s,r)
            c['strategy_samples']+=1
            for p in POLICIES[1:]:
                for s,r in results[p].items():
                    if r!=results['strict'][s]:c[f'strategy/{p}/vs_strict/{s}/different']+=1;emit(dict(kind='strategy_difference',policy=p,strategy=s,cutoff=cut,strict=results['strict'][s],alternative=r,diagnostic_only=True))
    return dict(counts=dict(c),aggregate_sha256={f'{p}/{m}':h.hexdigest() for (p,m),h in hashes.items()},**BLOCKED)
