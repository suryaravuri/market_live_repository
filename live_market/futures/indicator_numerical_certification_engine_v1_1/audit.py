"""Exhaustive V1-equivalent results with exact-input reuse and compact evidence."""
from collections import Counter, defaultdict
import hashlib
import numpy as np
import pandas as pd
from . import TOLERANCE
from .reference import adjudicate,cached_bands
from ..indicator_numerical_certification_engine_v1 import audit as old
from ..indicator_numerical_certification_engine_v1.audit import (
    POLICIES,PROFILES,FRAMES,ALL_FIELDS,BB,PRICE,PAIRS,SCHEMA,
    registry,load,prepare,sequences,calculate,reset_reason,asfloat,view_frame,
    fixtures,fixture_audit,casekey,independent_vwap,at,v1,BLOCKED,encode)

CONTEXTS=tuple((p,q) for p in POLICIES for q in PROFILES)

def exact_frame_equal(a,b):
    if not a.equals(b):return False
    for k in a.select_dtypes(include=['floating']).columns:
        x=a[k].to_numpy();y=b[k].to_numpy()
        if np.any((x==0)&(np.signbit(x)!=np.signbit(y))):return False
    return True

def frame_plan(seq,m,perf):
    """Prove equality using DataFrame.equals and exact V2 reset reason vectors.
    No hashes alone, rounding, tolerance, or policy name assumptions."""
    unique=[];grouped={}
    for p in POLICIES:
        d=seq[p][m]
        index=next((i for i,(x,_,_) in enumerate(unique) if exact_frame_equal(d,x)),None)
        if index is None:
            records=d.to_dict('records')
            prior=[None,*records[:-1]] if records else []
            reasons={q:tuple(reset_reason(q,a,b,m) for a,b in zip(prior,records)) for q in PROFILES}
            index=len(unique);unique.append((d,reasons,p))
        d,reasons,_=unique[index]
        for q in PROFILES:grouped.setdefault((index,reasons[q]),[]).append((p,q))
    perf['logical_aggregation_sequences']+=len(POLICIES)
    perf['unique_aggregation_sequences']+=len(unique)
    perf['logical_indicator_calculations']+=len(CONTEXTS)
    perf['unique_indicator_calculations']+=len(grouped)
    return [(unique[i][0],r,contexts) for (i,r),contexts in grouped.items()]

def calculated_groups(seq,m,perf):
    for i,(d,expected,contexts) in enumerate(frame_plan(seq,m,perf)):
        reasons,age,values=calculate(d,contexts[0][1],m)
        if tuple(reasons)!=expected:raise ValueError('reset-plan identity mismatch')
        yield i,d,reasons,age,values,contexts

def prefix_check(full,partial,profile,m,cut,alias,p,c,emit,calculated=None):
    """Both empty => same causal result, independent of Pandas empty dtypes.
    Nonempty columns, exact original metadata and 1e-8 values remain checked."""
    if calculated is None:
        _,age,values=calculate(partial,profile,m)
        pv={name:view_frame(partial,val,age) for name,val in values.items()}
    else:
        age,pv=calculated
    c['prefix/checks']+=1
    f=full['stream'];expected=f[f.end<=cut].reset_index(drop=True)
    errors=[];columns=('ts','end','last','publisher_id','instrument_id','open','high','low','close','volume','session')
    if any(k not in expected or k not in partial for k in columns):
        errors.append('schema')
    elif len(expected)!=len(partial):errors.append('row_count')
    elif not len(expected):
        # Ignore only empty dtype differences, never a missing method/column
        # or an unexpected row in a different calculator.
        if len(age):errors.append('warmup')
        for name,d in full.items():
            if name not in pv or any(k not in d or k not in pv[name] for k in ALL_FIELDS):
                errors.append(name+'/schema')
            elif len(d[d.end<=cut]) or len(pv[name]):errors.append(name+'/row_count')
        if not errors:c['prefix/empty_equal']+=1
    else:
        for k in columns:
            if not expected[k].equals(partial[k].reset_index(drop=True)):errors.append(k)
        if not np.array_equal(expected.warmup_rows.to_numpy(),age):errors.append('warmup')
        for name,d in full.items():
            a=d[d.end<=cut][list(ALL_FIELDS)].to_numpy(dtype=float);b=pv[name][list(ALL_FIELDS)].to_numpy(dtype=float)
            if not np.allclose(a,b,rtol=0,atol=TOLERANCE,equal_nan=True):errors.append(name+'/indicators')
    if errors:
        c['prefix/failures']+=1;emit(dict(kind='prefix_failure',alias=alias,policy=p,profile=profile,minutes=m,cutoff=cut,checks=errors,expected_rows=len(expected),actual_rows=len(partial)))
    return pv

def compare_group(d,values,age,alias,contexts,m,tick,emit,c,maxima,targets,seen):
    """Every V1 pair/field/row is counted; emit one row bundle for exact group."""
    aclose=d.close.to_numpy(dtype=float);metrics={};maxlocal={};bad_fields={}
    arrays={name:{f:v[f].to_numpy() for f in ALL_FIELDS} for name,v in values.items()}
    for field in ALL_FIELDS:
        bads=[]
        for left,right in PAIRS:
            a,b=arrays[left][field],arrays[right][field]
            if np.isinf(a).any() or np.isinf(b).any():raise ValueError('infinite result')
            paired=np.isfinite(a)&np.isfinite(b);missing=np.isfinite(a)^np.isfinite(b)
            error=np.where(paired,np.abs(a-b),0.);bad=missing|(error>TOLERANCE)
            k=left+'_vs_'+right+'/'+field
            metrics.update({k+'/rows':len(a),k+'/finite_pairs':int(paired.sum()),k+'/both_missing':int((~np.isfinite(a)&~np.isfinite(b)).sum()),k+'/missing_mismatch':int(missing.sum()),k+'/over_tolerance':int(bad.sum())})
            if field in PRICE or field=='session_vwap':
                metrics[k+'/at_least_one_tick']=int((paired&(error>=tick)).sum())
                metrics[k+'/different_rounded_tick']=int((paired&(np.rint(a/tick)!=np.rint(b/tick))).sum())
            if paired.any():
                i=int(np.argmax(np.where(paired,error,-1.)));e=float(error[i])
                maxlocal[k]=dict(absolute_error=e,ts=d.ts.iloc[i].isoformat(),left=asfloat(a[i]),right=asfloat(b[i]),ticks=e/tick if field in PRICE or field=='session_vwap' else None)
            if bad.any():bads.append((left,right,bad,error,paired))
        if bads:bad_fields[field]=bads
    for p,q in contexts:
        prefix=f'{m}/{p}/{q}/'
        for k,n in metrics.items():c[prefix+k]+=n
        for k,v in maxlocal.items():
            key=prefix+k
            if key not in maxima or v['absolute_error']>maxima[key]['absolute_error']:maxima[key]=v
    cuts={ctx:set() for ctx in contexts}
    if bad_fields:
        any_bad=np.zeros(len(d),dtype=bool)
        for group in bad_fields.values():
            for _,_,bad,_,_ in group:any_bad|=bad
        # itertuples avoids constructing a Series for every mismatch row.
        columns=list(d.columns);ix={k:i for i,k in enumerate(columns)}
        for i,row in enumerate(d.itertuples(index=False,name=None)):
            if not any_bad[i]:continue
            get=lambda key:row[ix[key]]
            fields=[]
            for field,bads in bad_fields.items():
                comparisons=[]
                for left,right,bad,error,paired in bads:
                    if not bad[i]:continue
                    e=float(error[i]) if paired[i] else None
                    comparisons.append(dict(left_method=left,right_method=right,left=asfloat(arrays[left][field][i]),right=asfloat(arrays[right][field][i]),absolute_error=e,error_ticks=e/tick if e is not None and (field in PRICE or field=='session_vwap') else None))
                if not comparisons:continue
                detail=dict(field=field,comparisons=comparisons)
                if field in BB and age[i]>=20:
                    detail['adjudication']=adjudicate(aclose[i-19:i+1],field,{name:asfloat(v[field][i]) for name,v in arrays.items()})
                if field not in BB:
                    for ctx in contexts:cuts[ctx].add(get('end'))
                fields.append(detail)
            emit(dict(kind='numerical_bundle',contexts=[list(x) for x in contexts],row=dict(alias=alias,minutes=m,ts=get('ts'),end=get('end'),session=get('session'),contract_segment=int(get('contract_segment')),publisher_id=int(get('publisher_id')),instrument_id=int(get('instrument_id')),tolerance=TOLERANCE,tick_size=tick,input_ohlcv={k:float(get(k)) for k in ('open','high','low','close','volume')},warmup_rows=int(age[i])),fields=fields))
    # Reproduce V1 exact historical-case accounting separately, including misses.
    if alias=='ES.c.0' and any(q=='session_reset' for _,q in contexts):
        for p,q in contexts:
            if q!='session_reset':continue
            relevant=[(k,r) for k,r in targets.items() if k[0]==p and k[1]==m]
            for key,r in relevant:
                t=pd.Timestamp(key[2]);field=key[3];i=int(d.ts.searchsorted(t))
                if i>=len(d) or d.ts.iat[i]!=t:continue
                if key in seen:raise ValueError('duplicate ES case')
                seen.add(key);window=aclose[i-19:i+1].tolist() if age[i]>=20 else []
                vals={name:asfloat(v[field][i]) for name,v in arrays.items()}
                error=abs(vals['pandas']-vals['stream']) if None not in (vals['pandas'],vals['stream']) else None
                same_window=window==r['window'];reproduced=bool(same_window and error is not None and error>TOLERANCE)
                stable_pass=vals['stable'] is not None and vals['stream'] is not None and abs(vals['stable']-vals['stream'])<=TOLERANCE
                c['es_historical/seen']+=1;c['es_historical/window_match']+=same_window;c['es_historical/pandas_mismatch_reproduced']+=reproduced;c['es_historical/stable_stream_pass']+=stable_pass;c['es_historical/exact_pandas_match']+=vals['pandas']==r['expected_pandas'];c['es_historical/exact_stream_match']+=vals['stream']==r['actual_engine']
                event=dict(kind='es_historical_replay',alias=alias,policy=p,profile=q,minutes=m,ts=t,field=field,values=vals,archived_pandas=r['expected_pandas'],archived_stream=r['actual_engine'],same_window=same_window,original_mismatch_reproduced=reproduced,exact_pandas_value_match=vals['pandas']==r['expected_pandas'],exact_stream_value_match=vals['stream']==r['actual_engine'],stable_stream_pass=stable_pass,absolute_error=error,tolerance=TOLERANCE)
                if len(window)==20:
                    ad=adjudicate(window,field,vals);event.update(ad);c['es_historical/decimal_stable_stream_pass']+=bool(ad['decimal_within_tolerance']['stable'] and ad['decimal_within_tolerance']['stream'])
                emit(event);cuts[p,q].add(d.end.iat[i])
    return cuts

def frame_bytes(d,age,val):
    f=pd.concat([d[list(SCHEMA[:-1])],pd.Series(age,name='warmup_rows'),val],axis=1)
    return f[[*SCHEMA[:-1],'warmup_rows',*ALL_FIELDS]].to_csv(index=False,header=False,float_format='%.17g',na_rep='NULL',lineterminator='\n').encode()

def summary(counts,maxima,hashes,cases,seen,saved,perf):
    stable_errors=sum(n for k,n in counts.items() if '/stable_vs_stream/' in k and k.endswith('/over_tolerance'))
    stable_pairs={k:n for k,n in counts.items() if '/stable_vs_stream/' in k and k.endswith('/finite_pairs')}
    no_finite=[k.removesuffix('/finite_pairs') for k,n in sorted(stable_pairs.items()) if n==0]
    strategy_diff=sum(n for k,n in counts.items() if k.startswith('strategy/') and '/stable_vs_stream/' in k and k.endswith('/different'))
    return dict(counts=dict(counts),maximum_errors=maxima,fingerprints={k:h.hexdigest() for k,h in hashes.items()},es_saved_cases=saved,
                no_finite_comparisons=no_finite,numerical_checks=dict(stable_stream_over_tolerance=stable_errors,stable_stream_finite_pairs=sum(stable_pairs.values()),no_finite_fields=len(no_finite),matrix_combinations=len(hashes)//3,stable_stream_strategy_differences=strategy_diff,prefix_checks=counts['prefix/checks'],prefix_failures=counts['prefix/failures'],prefix_strategy_failures=counts['prefix/strategy_failures'],es_expected=len(cases),es_historical_seen=len(seen),es_historical_reproduced=counts['es_historical/pandas_mismatch_reproduced'],es_historical_decimal_pass=counts['es_historical/decimal_stable_stream_pass'],es_historical_exact_pandas=counts['es_historical/exact_pandas_match'],es_historical_exact_stream=counts['es_historical/exact_stream_match']),
                optimization=dict(perf),**BLOCKED)

def audit(rows,alias,emit,step=100,progress=lambda message:None):
    if step<1:raise ValueError('positive sample step required')
    cached_bands.cache_clear()
    registry();root=alias.split('.')[0];spec=load()[root];tick=float(spec['tick']);mult=float(spec['multiplier'])
    raw=prepare(rows,alias);counts=Counter(input_rows=len(raw));maxima={};hashes={};perf=Counter()
    cases={casekey(r):r for r in fixtures()['cases']} if alias=='ES.c.0' else {};seen=set()
    saved=fixture_audit(emit) if cases else None
    for cid,contract in raw.groupby('contract_segment',sort=False):
        counts['contract_segments']+=1
        progress(f'{alias}: segment {cid}/{raw.contract_segment.nunique()} ({len(contract):,} minutes)')
        seq=sequences(contract,root)
        positions=sorted({min(len(contract)-1,121),min(len(contract)-1,1701)}-{len(contract)-1})
        prefixes=[]
        for i in positions:
            sub=contract.iloc[:i+1].copy()
            sub['independent_session_vwap']=independent_vwap(sub.high,sub.low,sub.close,sub.volume,sub.session.ne(sub.session.shift()).cumsum())
            prefixes.append((contract.ts.iloc[i]+pd.Timedelta(minutes=1),sequences(sub,root)))
        views={ctx:{name:{} for name in ('stable','pandas','stream')} for ctx in CONTEXTS}
        cuts={ctx:set() for ctx in CONTEXTS};signature={ctx:[] for ctx in CONTEXTS}
        pv_all={cut:{ctx:{name:{} for name in ('stable','pandas','stream')} for ctx in CONTEXTS} for cut,_ in prefixes}
        pv_sig={cut:{ctx:[] for ctx in CONTEXTS} for cut,_ in prefixes}
        for m in FRAMES:
            for gid,d,reasons,age,values,contexts in calculated_groups(seq,m,perf):
                reason_counts=Counter(reasons)
                for p,q in contexts:
                    k=f'{m}/{p}/{q}/';counts[k+'rows']+=len(d);signature[p,q].append(gid)
                    for reason,n in reason_counts.items():
                        if reason:counts[k+'reset/'+('ROLLOVER' if reason=='INITIAL' and cid>1 else reason)]+=n
                for name,val in values.items():
                    data=frame_bytes(d,age,val);view=view_frame(d,val,age)
                    for p,q in contexts:
                        k=f'{m}/{p}/{q}/';counts[k+name+'/ema50_ready']+=int(val.ema50.notna().sum());counts[k+name+'/ema200_ready']+=int(val.ema200.notna().sum())
                        hashes.setdefault(k+name,hashlib.sha256()).update(data);views[p,q][name][m]=view
                del data
                anomalies=compare_group(d,values,age,alias,contexts,m,tick,emit,counts,maxima,cases,seen)
                for ctx,x in anomalies.items():cuts[ctx].update(x)
            for cut,seq_prefix in prefixes:
                for gid,d,_,age,values,contexts in calculated_groups(seq_prefix,m,perf):
                    pv={name:view_frame(d,val,age) for name,val in values.items()}
                    for p,q in contexts:
                        full={name:fs[m] for name,fs in views[p,q].items()}
                        result=prefix_check(full,d,q,m,cut,alias,p,counts,emit,(age,pv))
                        for name in result:pv_all[cut][p,q][name][m]=result[name]
                        pv_sig[cut][p,q].append(gid)
            progress(f'{alias}: segment {cid}, {m}m complete (all policies/profiles)')
        # Full strategy reuse requires equality of all four frames AND sampled anomaly cuts.
        sg=defaultdict(list)
        for ctx in CONTEXTS:sg[(tuple(signature[ctx]),frozenset(cuts[ctx]))].append(ctx)
        perf['logical_strategy_groups']+=len(CONTEXTS);perf['unique_strategy_groups']+=len(sg)
        for contexts in sg.values():
            p,q=contexts[0];local=Counter()
            def send(event):
                for p2,q2 in contexts:emit({**event,'policy':p2,'profile':q2})
            old.strategies(contract,views[p,q],cuts[p,q],alias,p,q,tick,mult,step,local,send)
            prefix=f'strategy/{p}/{q}/'
            for p2,q2 in contexts:
                for k,n in local.items():
                    if not k.startswith(prefix):raise ValueError('strategy counter schema changed')
                    counts[f'strategy/{p2}/{q2}/'+k[len(prefix):]]+=n
        for cut,_ in prefixes:
            group=defaultdict(list)
            for ctx in CONTEXTS:group[(tuple(signature[ctx]),tuple(pv_sig[cut][ctx]))].append(ctx)
            for contexts in group.values():
                p,q=contexts[0]
                for name,fs in views[p,q].items():
                    a=v1.decision(contract.iloc[:1],{m:at(d,cut) for m,d in fs.items()},cut,tick,mult)
                    b=v1.decision(contract.iloc[:1],{m:at(d,cut) for m,d in pv_all[cut][p,q][name].items()},cut,tick,mult)
                    counts['prefix/strategy_checks']+=len(contexts)
                    if a!=b:
                        counts['prefix/strategy_failures']+=len(contexts)
                        for p2,q2 in contexts:emit(dict(kind='prefix_strategy_failure',alias=alias,policy=p2,profile=q2,method=name,cutoff=cut,full=a,prefix=b))
        del views,pv_all,pv_sig,seq,prefixes
    for key in sorted(cases.keys()-seen):
        counts['es_historical/missing']+=1
        emit(dict(kind='es_case_missing',alias=alias,policy=key[0],minutes=key[1],ts=key[2],field=key[3]))
    info=cached_bands.cache_info();perf['decimal_cache_hits']=info.hits;perf['decimal_cache_misses']=info.misses;perf['decimal_cache_maxsize']=info.maxsize
    cached_bands.cache_clear()
    return summary(counts,maxima,hashes,cases,seen,saved,perf)
