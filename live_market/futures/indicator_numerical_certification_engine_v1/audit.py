"""Read-only identical-input numerical comparisons using V2 policy contracts."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from . import TOLERANCE
from .reference import FIELDS, BB, PRICE, batch, stable_bands, adjudicate, independent_vwap
from ..trade_event_aggregation_engine_v2.audit import (
    POLICIES, PROFILES, FRAMES, resolve, registry, validate, buckets, completed,
    reset_reason, load, v1, record, BLOCKED, encode)
from ..unified_indicator_engine_v1_1.engine import Engine
from ..strategy_readiness_engine.audit import qualified

FIXTURE=Path(__file__).with_name('es_regression_cases.json')
ALL_FIELDS=(*FIELDS,'session_vwap')
PAIRS=(('pandas','stream'),('stable','stream'),('pandas','stable'))
SCHEMA=('ts','end','last','session','contract_segment','publisher_id','instrument_id',
        'open','high','low','close','volume','expected','observed','suspect_observed','session_vwap')

def fixtures():
    doc=json.loads(FIXTURE.read_text(encoding='utf-8'))
    rows=doc['cases']
    if len(rows)!=64 or len({casekey(x) for x in rows})!=64:raise ValueError('invalid ES fixture')
    return doc

def casekey(r):return (r['policy'],int(r['minutes']),pd.Timestamp(r['ts']).isoformat(),r['field'])

def fixture_audit(emit):
    doc=fixtures(); c=Counter()
    for r in doc['cases']:
        k=r['field'];stable=float(stable_bands(r['window'])[-1,BB.index(k)])
        p=r['expected_pandas'];stream=r['actual_engine']
        a=adjudicate(r['window'],k,dict(saved_pandas=p,saved_stream=stream,stable_batch=stable))
        c['cases']+=1;c['saved_over_tolerance']+=abs(p-stream)>TOLERANCE
        c['stable_decimal_pass']+=bool(a['decimal_within_tolerance']['stable_batch'])
        c['saved_stream_decimal_pass']+=bool(a['decimal_within_tolerance']['saved_stream'])
        c['saved_pandas_decimal_fail']+=not a['decimal_within_tolerance']['saved_pandas']
        emit(dict(kind='es_saved_case',**{k:v for k,v in r.items() if k not in ('kind','window')},stable_batch=stable,**a))
    return dict(counts=dict(c),source_archive=doc['source_archive'],archive_sha256=doc['archive_sha256'],member_sha256=doc['member_sha256'],original_manifest=doc['original_manifest'])

def prepare(rows,alias):
    d=pd.DataFrame(rows).copy()
    if d.empty:raise ValueError('empty input')
    if 'alias' in d and not d.alias.eq(alias).all():raise ValueError('alias mismatch')
    d.ts=pd.to_datetime(d.ts,utc=True);d=d.sort_values('ts').reset_index(drop=True)
    if d.ts.duplicated().any() or not d.ts.eq(d.ts.dt.floor('min')).all():raise ValueError('invalid minute timestamps')
    validate(d.iloc[:1])
    root=alias.split('.')[0]
    d['session']=[str(resolve(root,t.to_pydatetime())[0]) for t in d.ts]
    d['contract_segment']=d[['publisher_id','instrument_id']].ne(d[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    g=d[['session','contract_segment']].ne(d[['session','contract_segment']].shift()).any(axis=1).cumsum()
    # Independent source-minute VWAP (session AND rollover reset; never gap-reset).
    d['independent_session_vwap']=independent_vwap(d.high,d.low,d.close,d.volume,g)
    return d

def sequences(contract,root):
    """Reuse V2 selection and production completed() on each same-session contract block."""
    result={p:{m:[] for m in FRAMES} for p in POLICIES}
    cid=int(contract.contract_segment.iloc[0])
    if contract.contract_segment.nunique()!=1:raise ValueError('mixed contract segment')
    groups=contract.session.ne(contract.session.shift()).cumsum()
    for _,g0 in contract.groupby(groups,sort=False):
        g=g0.copy();validate(g)
        pv=(g.high+g.low+g.close)/3*g.volume
        g['session_vwap']=pv.cumsum()/g.volume.cumsum().replace(0,np.nan)
        lo=g.ts.iloc[0];hi=g.ts.iloc[-1]+pd.Timedelta(minutes=1)
        meta=g.assign(suspect=[resolve(root,t.to_pydatetime())[1]!='PROVISIONAL_OPEN' for t in g.ts])
        independent_at=dict(zip(g.ts,g.independent_session_vwap))
        for m in FRAMES:
            bs=buckets(g,m,root,lo,hi)
            strict=[b for b in bs if b['observed']==m]
            ev=[b for b in strict if not b['suspect_observed']]
            prod=completed(g,m,hi).to_dict('records')
            # Locate exact actual constituents (no inferred minute / no empty candle).
            # Vectorized exact constituent inventory, no per-minute DataFrame allocation.
            info=meta.groupby(g.ts.dt.floor(f'{m}min'),sort=False).agg(
                observed=('ts','size'),last=('ts','last'),suspect=('suspect','sum'))
            info={t:(int(n),last,float(independent_at[last]),int(s)) for t,n,last,s in info.itertuples()}
            for p,items in zip(POLICIES,(strict,bs,ev,prod)):
                for b in items:
                    t=pd.Timestamp(b['ts']);end=t+pd.Timedelta(minutes=m)
                    observed,last,independent,suspect=info[t.floor(f'{m}min')]
                    if last+pd.Timedelta(minutes=1)>end or end>hi or t<lo:
                        raise ValueError('noncausal V2 bucket')
                    if p!='production' and (b['observed']!=observed or b['last']!=last):raise ValueError('constituent disagreement')
                    r={k:b[k] for k in ('ts','publisher_id','instrument_id','open','high','low','close','volume','session_vwap')}
                    r.update(end=end,last=last,session=g.session.iloc[0],contract_segment=cid,
                             observed=observed,expected=m,suspect_observed=suspect,independent_session_vwap=independent)
                    result[p][m].append(r)
    return {p:{m:pd.DataFrame(rs,columns=(*SCHEMA,'independent_session_vwap')) for m,rs in fs.items()} for p,fs in result.items()}

def resets_and_stream(d,profile,m):
    reasons=[];out=[];prev=None;e=Engine();age=[];n=0
    for r in d.to_dict('records'):
        reason=reset_reason(profile,prev,r,m)
        if reason:n=0
        n+=1;age.append(n);reasons.append(reason)
        out.append(e.update(r,session=r['session'],resets=(reason,) if reason else ()))
        prev=r
    return reasons,np.asarray(age,dtype=int),pd.DataFrame(out,columns=FIELDS,dtype=float)

def calculate(d,profile,m):
    if not d.empty and (not d.ts.is_monotonic_increasing or not d.end.is_monotonic_increasing or d.ts.duplicated().any()):
        raise ValueError('unsorted/duplicate aggregate or availability')
    reasons,age,stream=resets_and_stream(d,profile,m)
    stable,pandas=batch(d,[bool(x) for x in reasons])
    # VWAP is deliberately separated: Engine.vwap uses aggregated typical prices
    # and all reset reasons; session_vwap is constituent-minute, independent of profile.
    stream['session_vwap']=d.session_vwap.to_numpy(dtype=float)
    stable['session_vwap']=d.independent_session_vwap.to_numpy(dtype=float)
    pandas['session_vwap']=d.session_vwap.to_numpy(dtype=float)
    return reasons,age,{'stream':stream,'stable':stable,'pandas':pandas}

def asfloat(v):return float(v) if np.isfinite(v) else None

def hash_frame(h,d,fields):
    # Explicit ordered serialization; portable and stable across runs with same inputs.
    h.update(d[list(fields)].to_csv(index=False,header=False,float_format='%.17g',na_rep='NULL',lineterminator='\n').encode())

def compare(d,values,age,alias,p,q,m,tick,emit,c,maxima,targets,seen):
    prefix=f'{m}/{p}/{q}/';cuts=set()
    aclose=d.close.to_numpy(dtype=float)
    for left,right in PAIRS:
        for field in ALL_FIELDS:
            a=values[left][field].to_numpy();b=values[right][field].to_numpy()
            if np.isinf(a).any() or np.isinf(b).any():raise ValueError('infinite result')
            paired=np.isfinite(a)&np.isfinite(b);missing=np.isfinite(a)^np.isfinite(b)
            error=np.where(paired,np.abs(a-b),0.)
            bad=missing|(error>TOLERANCE)
            k=prefix+left+'_vs_'+right+'/'+field
            c[k+'/rows']+=len(a);c[k+'/finite_pairs']+=int(paired.sum());c[k+'/both_missing']+=int((~np.isfinite(a)&~np.isfinite(b)).sum())
            c[k+'/missing_mismatch']+=int(missing.sum());c[k+'/over_tolerance']+=int(bad.sum())
            if field in PRICE or field=='session_vwap':
                c[k+'/at_least_one_tick']+=int((paired&(error>=tick)).sum())
                c[k+'/different_rounded_tick']+=int((paired&(np.rint(a/tick)!=np.rint(b/tick))).sum())
            if paired.any():
                i=int(np.argmax(np.where(paired,error,-1.)));e=float(error[i])
                if k not in maxima or e>maxima[k]['absolute_error']:
                    maxima[k]=dict(absolute_error=e,ts=d.ts.iloc[i].isoformat(),left=asfloat(a[i]),right=asfloat(b[i]),ticks=e/tick if field in PRICE or field=='session_vwap' else None)
            for i in np.flatnonzero(bad):
                row=d.iloc[i];e=float(error[i]) if paired[i] else None
                event=dict(kind='numerical_mismatch',alias=alias,policy=p,profile=q,minutes=m,ts=row.ts,end=row.end,session=row.session,contract_segment=int(row.contract_segment),publisher_id=int(row.publisher_id),instrument_id=int(row.instrument_id),field=field,left_method=left,right_method=right,left=asfloat(a[i]),right=asfloat(b[i]),absolute_error=e,tolerance=TOLERANCE,tick_size=tick,input_ohlcv={k:float(row[k]) for k in ('open','high','low','close','volume')},error_ticks=e/tick if e is not None and (field in PRICE or field=='session_vwap') else None,warmup_rows=int(age[i]))
                if field in BB and age[i]>=20:
                    event.update(adjudicate(aclose[i-19:i+1],field,{name:asfloat(v[field].iat[i]) for name,v in values.items()}))
                emit(event)
                # BB is not read by the current evaluator. Audit it exhaustively numerically;
                # sample its strategy effect via the shared mature grid and ES fixtures.
                if field not in BB:cuts.add(row.end)
    # Reproduce ALL archived ES keys on the original session-local policy, irrespective of outcome.
    if alias=='ES.c.0' and q=='session_reset':
        for i,t in enumerate(d.ts):
            for field in ('bb_upper','bb_lower'):
                key=(p,m,t.isoformat(),field)
                if key not in targets:continue
                if key in seen:raise ValueError('duplicate ES case')
                seen.add(key);r=targets[key];window=aclose[i-19:i+1].tolist() if age[i]>=20 else []
                vals={name:asfloat(v[field].iat[i]) for name,v in values.items()}
                error=abs(vals['pandas']-vals['stream']) if None not in (vals['pandas'],vals['stream']) else None
                same_window=window==r['window'];reproduced=bool(same_window and error is not None and error>TOLERANCE)
                stable_pass=vals['stable'] is not None and vals['stream'] is not None and abs(vals['stable']-vals['stream'])<=TOLERANCE
                c['es_historical/seen']+=1;c['es_historical/window_match']+=same_window;c['es_historical/pandas_mismatch_reproduced']+=reproduced;c['es_historical/stable_stream_pass']+=stable_pass;c['es_historical/exact_pandas_match']+=vals['pandas']==r['expected_pandas'];c['es_historical/exact_stream_match']+=vals['stream']==r['actual_engine']
                event=dict(kind='es_historical_replay',alias=alias,policy=p,profile=q,minutes=m,ts=t,field=field,values=vals,archived_pandas=r['expected_pandas'],archived_stream=r['actual_engine'],same_window=same_window,original_mismatch_reproduced=reproduced,exact_pandas_value_match=vals['pandas']==r['expected_pandas'],exact_stream_value_match=vals['stream']==r['actual_engine'],stable_stream_pass=stable_pass,absolute_error=error,tolerance=TOLERANCE)
                if len(window)==20:
                    ad=adjudicate(window,field,vals);event.update(ad);c['es_historical/decimal_stable_stream_pass']+=bool(ad['decimal_within_tolerance']['stable'] and ad['decimal_within_tolerance']['stream'])
                emit(event);cuts.add(d.end.iat[i])
    return cuts

def view_frame(d,values,age):
    out=d.copy()
    for k in ALL_FIELDS:out[k]=values[k].to_numpy()
    out['warmup_rows']=age
    return out

def at(d,cut):
    n=int(d.end.searchsorted(cut,side='right'))
    if not n:return d.iloc[:0]
    start=max(0,n-2) if d.warmup_rows.iat[n-1]>1 else n-1
    out=d.iloc[start:n]
    if not (out.end<=cut).all() or not (out['last']+pd.Timedelta(minutes=1)<=out.end).all():raise ValueError('look-ahead')
    return out

def strategies(contract,views,anomaly_cuts,alias,p,q,tick,mult,step,c,emit):
    cuts=contract.ts+pd.Timedelta(minutes=1)
    # Same cutoffs across all three calculators, union of their mature candidates.
    mature=np.zeros(len(cuts),dtype=bool)
    for fs in views.values():
        ready=np.ones(len(cuts),dtype=bool)
        for d in fs.values():
            pos=d.end.searchsorted(cuts,side='right')
            ready &= np.r_[False,d.ema50.notna().to_numpy()][pos]
        mature |= ready
    key=f'strategy/{p}/{q}'
    inds=np.flatnonzero(mature);c[key+'/mature_candidates']+=len(inds)
    chosen=set(inds[::step])|{0,len(cuts)-1}
    # Include each ES regression cutoff and numerical anomaly availability,
    # mapping to the first actually observed minute cutoff at or after it.
    for cut in anomaly_cuts:
        i=int(cuts.searchsorted(cut,side='left'))
        if i<len(cuts):chosen.add(i)
    raw=contract.iloc[:1]
    for i in sorted(chosen):
        cut=cuts.iloc[i];c[key+'/sampled']+=1
        vv={name:{m:at(d,cut) for m,d in fs.items()} for name,fs in views.items()}
        results={name:v1.decision(raw,fs,cut,tick,mult) for name,fs in vv.items()}
        for name,rs in results.items():
            for s,r in rs.items():
                if r['actionable']:raise ValueError('unexpected actionable result')
                record(c,key+'/'+name,s,r)
        for left,right in PAIRS:
            for s,a in results[left].items():
                b=results[right][s];k=f'{key}/{left}_vs_{right}/{s}/'
                c[k+'compared']+=1;c[k+'both_ready']+=a['coverage']==b['coverage']==100
                c[k+'different']+=a!=b
                changes={f:[a.get(f),b.get(f)] for f in a.keys()|b.keys() if a.get(f)!=b.get(f)}
                if qualified(a)!=qualified(b):changes['qualified']=[qualified(a),qualified(b)]
                for f in changes:c[k+'different/'+f]+=1
                if changes:
                    emit(dict(kind='strategy_difference',alias=alias,policy=p,profile=q,cutoff=cut,strategy=s,left_method=left,right_method=right,differences=changes,left=a,right=b,indicator_values={name:{str(m):{f:asfloat(d[f].iat[-1]) for f in ALL_FIELDS} for m,d in fs.items() if len(d)} for name,fs in vv.items()},diagnostic_only=True))

def prefix_check(full,partial,profile,m,cut,alias,p,c,emit):
    """Re-aggregate a real observed prefix, recalculate both batch and streaming."""
    reasons,age,values=calculate(partial,profile,m)
    c['prefix/checks']+=1
    f=full['stream'];expected=f[f.end<=cut].reset_index(drop=True)
    errors=[]
    if len(expected)!=len(partial):errors.append('row_count')
    else:
        for k in ('ts','end','last','publisher_id','instrument_id','open','high','low','close','volume','session'):
            if not expected[k].equals(partial[k].reset_index(drop=True)):errors.append(k)
        if not np.array_equal(expected.warmup_rows.to_numpy(),age):errors.append('warmup')
        for name,d in full.items():
            a=d[d.end<=cut][list(ALL_FIELDS)].to_numpy(dtype=float);b=values[name][list(ALL_FIELDS)].to_numpy(dtype=float)
            if not np.allclose(a,b,rtol=0,atol=TOLERANCE,equal_nan=True):errors.append(name+'/indicators')
    if errors:c['prefix/failures']+=1;emit(dict(kind='prefix_failure',alias=alias,policy=p,profile=profile,minutes=m,cutoff=cut,checks=errors,expected_rows=len(expected),actual_rows=len(partial)))
    return {name:view_frame(partial,val,age) for name,val in values.items()}

def audit(rows,alias,emit,step=100,progress=lambda message:None):
    if step<1:raise ValueError('positive sample step required')
    registry();root=alias.split('.')[0];spec=load()[root];tick=float(spec['tick']);mult=float(spec['multiplier'])
    raw=prepare(rows,alias);counts=Counter(input_rows=len(raw));maxima={};hashes={}
    cases={casekey(r):r for r in fixtures()['cases']} if alias=='ES.c.0' else {};seen=set()
    # Offline archive checks are distinct from frozen DB replay.
    saved=fixture_audit(emit) if cases else None
    for cid,contract in raw.groupby('contract_segment',sort=False):
        counts['contract_segments']+=1
        progress(f'{alias}: contract segment {cid}/{raw.contract_segment.nunique()} ({len(contract):,} minutes)')
        seq=sequences(contract,root)
        # Real historical prefix re-aggregation at two bounded observed cutoffs.
        # The early cutoff is usually within a 60m bucket; later cutoff crosses session where possible.
        positions=sorted({min(len(contract)-1,121),min(len(contract)-1,1701)}-{len(contract)-1})
        prefixes=[]
        for i in positions:
            sub=contract.iloc[:i+1].copy()
            sub['independent_session_vwap']=independent_vwap(sub.high,sub.low,sub.close,sub.volume,sub.session.ne(sub.session.shift()).cumsum())
            prefixes.append((contract.ts.iloc[i]+pd.Timedelta(minutes=1),sequences(sub,root)))
        for p in POLICIES:
            for q in PROFILES:
                views={name:{} for name in ('stable','pandas','stream')};anomaly_cuts=set();prefix_views={cut:{name:{} for name in views} for cut,_ in prefixes}
                for m in FRAMES:
                    d=seq[p][m];reasons,age,values=calculate(d,q,m)
                    k=f'{m}/{p}/{q}/';counts[k+'rows']+=len(d)
                    for reason,n in Counter(reasons).items():
                        if reason:counts[k+'reset/'+('ROLLOVER' if reason=='INITIAL' and cid>1 else reason)]+=n
                    for name,val in values.items():
                        counts[k+name+'/ema50_ready']+=int(val.ema50.notna().sum())
                        counts[k+name+'/ema200_ready']+=int(val.ema200.notna().sum())
                        hash_frame(hashes.setdefault(k+name,hashlib.sha256()),pd.concat([d[list(SCHEMA[:-1])],pd.Series(age,name='warmup_rows'),val],axis=1),[*SCHEMA[:-1],'warmup_rows',*ALL_FIELDS])
                        views[name][m]=view_frame(d,val,age)
                    anomaly_cuts.update(compare(d,values,age,alias,p,q,m,tick,emit,counts,maxima,cases,seen))
                    for cut,seq_prefix in prefixes:
                        pv=prefix_check({name:fs[m] for name,fs in views.items()},seq_prefix[p][m],q,m,cut,alias,p,counts,emit)
                        for name in views:prefix_views[cut][name][m]=pv[name]
                for cut,_ in prefixes:
                    for name,fs in views.items():
                        a=v1.decision(contract.iloc[:1],{m:at(d,cut) for m,d in fs.items()},cut,tick,mult)
                        b=v1.decision(contract.iloc[:1],{m:at(d,cut) for m,d in prefix_views[cut][name].items()},cut,tick,mult)
                        counts['prefix/strategy_checks']+=1
                        if a!=b:
                            counts['prefix/strategy_failures']+=1
                            emit(dict(kind='prefix_strategy_failure',alias=alias,policy=p,profile=q,method=name,cutoff=cut,full=a,prefix=b))
                strategies(contract,views,anomaly_cuts,alias,p,q,tick,mult,step,counts,emit)
                progress(f'{alias}: segment {cid} {p}/{q} finished')
    for key in sorted(cases.keys()-seen):
        counts['es_historical/missing']+=1
        emit(dict(kind='es_case_missing',alias=alias,policy=key[0],minutes=key[1],ts=key[2],field=key[3]))
    stable_errors=sum(n for k,n in counts.items() if '/stable_vs_stream/' in k and k.endswith('/over_tolerance'))
    stable_pairs={k:n for k,n in counts.items() if '/stable_vs_stream/' in k and k.endswith('/finite_pairs')}
    # Explicitly separate zero-maturity indicators from actual numerical passes.
    no_finite=[k.removesuffix('/finite_pairs') for k,n in sorted(stable_pairs.items()) if n==0]
    strategy_diff=sum(n for k,n in counts.items() if k.startswith('strategy/') and '/stable_vs_stream/' in k and k.endswith('/different'))
    return dict(counts=dict(counts),maximum_errors=maxima,fingerprints={k:h.hexdigest() for k,h in hashes.items()},es_saved_cases=saved,
                no_finite_comparisons=no_finite, numerical_checks=dict(stable_stream_over_tolerance=stable_errors,stable_stream_finite_pairs=sum(stable_pairs.values()),no_finite_fields=len(no_finite),matrix_combinations=len(hashes)//3,stable_stream_strategy_differences=strategy_diff,prefix_checks=counts['prefix/checks'],prefix_failures=counts['prefix/failures'],
                    prefix_strategy_failures=counts['prefix/strategy_failures'],es_expected=len(cases),es_historical_seen=len(seen),es_historical_reproduced=counts['es_historical/pandas_mismatch_reproduced'],
                    es_historical_decimal_pass=counts['es_historical/decimal_stable_stream_pass'],
                    es_historical_exact_pandas=counts['es_historical/exact_pandas_match'],es_historical_exact_stream=counts['es_historical/exact_stream_match']),
                **BLOCKED)
