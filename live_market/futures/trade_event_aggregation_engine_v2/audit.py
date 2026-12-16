"""Observed-candle research only; no certification or trading authorization."""
from collections import Counter, deque
from decimal import Decimal, localcontext
import hashlib
import pandas as pd
from ..trade_event_aggregation_engine.audit import (encode, START, END, index, fingerprint, BLOCKED, POLICIES, FRAMES, buckets, resolve, registry, validate, completed, analyze, load, v1, record)
from ..unified_indicator_engine_v1_1.engine import Engine
from ..production_aggregation_engine.audit import diff
PROFILES=('session_reset','contract_retention','gap_sensitive','evidence_aware')

def reference(values):
    with localcontext() as ctx:
        ctx.prec=60
        x=[Decimal(str(v)) for v in values]; mean=sum(x)/len(x)
        sd=(sum((v-mean)**2 for v in x)/len(x)).sqrt()
        return mean+2*sd,mean-2*sd

def regression(items,alias,p,m,emit,c):
    if not items:return
    e=Engine(); window=deque(maxlen=20)
    for r in analyze(pd.DataFrame(items)).to_dict('records'):
        y=v1.clean(e.update(r,session=r.get('session')));x=v1.clean(r);window.append(r['close'])
        for k in v1.KEYS:
            if k=='session_vwap':continue
            a,b=x.get(k),y.get(k);c['compared/'+k]+=1
            if diff({k:a},{k:b},(k,)):
                c['different/'+k]+=1
                event=dict(kind='indicator_mismatch',alias=alias,policy=p,minutes=m,ts=r['ts'],field=k,expected_pandas=a,actual_engine=b,absolute_error=abs(a-b) if a is not None and b is not None else None,tolerance=1e-8)
                if k in ('bb_upper','bb_lower') and len(window)==20:
                    ref=reference(window)[k=='bb_lower'];event.update(reference_decimal=str(ref),window=list(window),pandas_reference_error=str(abs(Decimal(str(a))-ref)) if a is not None else None,engine_reference_error=str(abs(Decimal(str(b))-ref)) if b is not None else None)
                emit(event)

def reset_reason(profile,prev,r,m):
    if prev is None:return 'INITIAL'
    if prev['contract_segment']!=r['contract_segment']:return 'ROLLOVER'
    if profile=='session_reset' and prev['session']!=r['session']:return 'SESSION'
    if profile in ('gap_sensitive','evidence_aware'):
        if r['ts']!=prev['end']:return 'UNRESOLVED_GAP'
        if r['suspect_observed'] or prev['suspect_observed'] or r['observed']<m or prev['observed']<m:return 'UNRESOLVED_COVERAGE'
    return None

def audit(rows,alias,emit,step=100):
    registry();root=alias.split('.')[0];spec=load()[root];c=Counter();raw=pd.DataFrame(rows);raw.ts=pd.to_datetime(raw.ts,utc=True);raw=raw.sort_values('ts').reset_index(drop=True)
    if raw.ts.duplicated().any():raise ValueError('duplicate minute')
    raw['session']=[str(resolve(root,t.to_pydatetime())[0]) for t in raw.ts]
    raw['contract_segment']=raw[['publisher_id','instrument_id']].ne(raw[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    seg=raw[['session','contract_segment']].ne(raw[['session','contract_segment']].shift()).any(axis=1).cumsum();c['input_rows']=len(raw)
    # Full frozen-window inventory, including empty and boundary buckets; no inferred contract ownership.
    for m in FRAMES:
        counts=raw.groupby(raw.ts.dt.floor(f'{m}min')).size();empty=pd.date_range(START,END,freq=f'{m}min',inclusive='left').difference(counts.index)
        c[f'{m}/empty_buckets']=len(empty)
        for t in empty:
            states=Counter(resolve(root,x.to_pydatetime())[1] for x in pd.date_range(t,periods=m,freq='min'))
            emit(dict(kind='empty_bucket',minutes=m,ts=t,expected=m,observed=0,schedule=dict(states),identity=None,diagnostic_only=True))
    # Process one contract and timeframe at a time to bound memory.
    hashes={};c['segments']=int(seg.nunique())
    for cid,contract in raw.groupby('contract_segment',sort=False):
        views={ (p,q):{} for p in POLICIES for q in PROFILES }
        for m in FRAMES:
            sequences={p:[] for p in POLICIES}
            for _,g in contract.groupby(seg.loc[contract.index],sort=False):
                validate(g);g=g.copy();pv=(g.high+g.low+g.close)/3*g.volume;g['session_vwap']=pv.cumsum()/g.volume.cumsum().replace(0,float('nan'))
                lo=g.ts.iloc[0];hi=g.ts.iloc[-1]+pd.Timedelta(minutes=1);bs=buckets(g,m,root,lo,hi);strict=[b for b in bs if b['observed']==m];ev=[b for b in strict if not b['suspect_observed']]
                prod=completed(g,m,hi).to_dict('records');observed=set(g.ts)
                for b in prod:
                    b['end']=b['ts']+pd.Timedelta(minutes=m)
                # Exact V1 session-local regression inputs, before V2 metadata enrichment.
                for p,items in zip(POLICIES,(strict,bs,ev,prod)):
                    if alias=='ES.c.0':
                        q=Counter();regression(items,alias,p,m,emit,q)
                        for k,n in q.items():c[f'{m}/{p}/v1_regression/{k}']+=n
                    for b in items:
                        r=dict(b);r['session']=g.session.iloc[0];r['contract_segment']=int(cid)
                        if p=='production':
                            start=r['ts'].floor(f'{m}min');slots=pd.date_range(start,periods=m,freq='min');present=[t for t in slots if t in observed];r['observed']=len(present);r['suspect_observed']=sum(resolve(root,t.to_pydatetime())[1]!='PROVISIONAL_OPEN' for t in present)
                        r['expected']=m;r['diagnostic_only']=True
                        if r["observed"]<m or r["suspect_observed"]:emit(dict(kind="coverage",policy=p,minutes=m,ts=r["ts"],expected=m,observed=r["observed"],suspect_observed=r["suspect_observed"],diagnostic_only=True))
                        sequences[p].append(r)
            for p,items in sequences.items():
                for profile in PROFILES:
                    key=f'{m}/{p}/{profile}/';e=Engine();prev=None;out=[];h=hashes.setdefault(key,hashlib.sha256());age=0
                    for r in items:
                        reason=reset_reason(profile,prev,r,m)
                        if reason:age=0;c[key+'reset/'+('ROLLOVER' if reason=='INITIAL' and cid>1 else reason)]+=1
                        age+=1;x={**r,**e.update(r,session=r['session'],resets=(reason,) if reason else ()), 'warmup_rows':age};out.append(x);prev=r
                        h.update((encode(x)+'\n').encode());c[key+'rows']+=1
                        for n in (50,200):c[key+f'ema{n}_ready']+=x['ema'+str(n)] is not None
                    d=pd.DataFrame(out) if out else pd.DataFrame(columns=['ts','end','ema50','warmup_rows']);views[p,profile][m]=d
        cuts=contract.ts+pd.Timedelta(minutes=1);selected={len(contract)-1}
        for (p,q),fs in views.items():
            mature=pd.Series(True,index=contract.index)
            for m,d in fs.items():
                pos=d.end.searchsorted(cuts,side='right') if len(d) else [0]*len(cuts);ready=d.ema50.notna().to_numpy();mature &= pd.Series([bool(n and ready[n-1]) for n in pos],index=contract.index)
            candidates=[i for i,ok in enumerate(mature) if ok];c[f'{p}/{q}/mature_candidates']+=len(candidates);selected.update(candidates[::step])
        for i in sorted(selected):
            cut=cuts.iloc[i];results={};c['strategy_samples']+=1
            for (p,q),fs in views.items():
                vv={}
                for m,d in fs.items():
                    n=int(d.end.searchsorted(cut,side='right')) if len(d) else 0;vv[m]=d.iloc[max(0,n-2):n] if n and d.iloc[n-1].warmup_rows>1 else d.iloc[max(0,n-1):n]
                rs=v1.decision(contract.iloc[:1],vv,cut,float(spec['tick']),float(spec['multiplier']));results[p,q]=rs
                for s,r in rs.items():
                    if r['actionable']:raise ValueError('unexpected actionable result')
                    record(c,f'strategy/{p}/{q}',s,r)
            base=results['strict','session_reset']
            for (p,q),rs in results.items():
                for s,r in rs.items():
                    if r!=base[s]:c[f'{p}/{q}/strategy_different']+=1;emit(dict(kind='strategy_difference',policy=p,profile=q,strategy=s,cutoff=cut,baseline=base[s],alternative=r,diagnostic_only=True))
    return dict(counts=dict(c),aggregate_sha256={k:h.hexdigest() for k,h in hashes.items()},**BLOCKED)
