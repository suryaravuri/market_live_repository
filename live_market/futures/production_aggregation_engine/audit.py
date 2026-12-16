"""Compare actual production prefixes with strict replay and independent minute evidence."""
import math
import types
from collections import Counter
import pandas as pd
from ..strategy_readiness_engine.audit import Cache, old, v1, views_at, PROFILES, qualified
from ..futures_trade_signals import completed
from ..futures_signals import signals, number
from ..session_calendar_engine_v2.schedule import resolve

FIELDS=('ts','publisher_id','instrument_id','open','high','low','close','volume','session_vwap',*v1.KEYS)

def diff(a,b,fields=FIELDS):
    out={}
    for k in fields:
        x,y=a.get(k),b.get(k)
        if x==y:continue
        if isinstance(x,(int,float)) and isinstance(y,(int,float)) and k not in ('publisher_id','instrument_id','volume') and math.isclose(x,y,abs_tol=1e-8,rel_tol=0):continue
        out[k]=[x,y]
    return out

def validate(raw):
    if raw.empty or raw.ts.duplicated().any() or not raw.ts.is_monotonic_increasing or (raw.ts!=raw.ts.dt.floor('min')).any():raise ValueError('invalid minute sequence')
    if len(raw[['publisher_id','instrument_id']].drop_duplicates())!=1:raise ValueError('mixed contract segment')
    if not __import__('numpy').isfinite(raw[['open','high','low','close','volume']].to_numpy(dtype=float)).all():raise ValueError('nonfinite OHLCV')
    if ((raw.low>raw[['open','close']].min(axis=1)) | (raw.high<raw[['open','close']].max(axis=1)) | (raw.volume<0)).any():raise ValueError('invalid OHLCV')

def bucket_evidence(raw,m,ts,cutoff,root):
    """UTC candidate bucket; absence outside segment is not proven vendor absence."""
    start=pd.Timestamp(ts).floor(f'{m}min');end=start+pd.Timedelta(minutes=m)
    lo=raw.ts.searchsorted(start);hi=raw.ts.searchsorted(min(end,cutoff));d=raw.iloc[lo:hi]
    observed=set(d.ts);missing=Counter();sessions=set();ids=set()
    for t in pd.date_range(start,end-pd.Timedelta(minutes=1),freq='min'):
        day,status=resolve(root,t.to_pydatetime());sessions.add(str(day))
        if t in observed:continue
        if t>=cutoff:missing['NOT_YET_ELAPSED']+=1
        elif t<raw.ts.iloc[0]:missing['BEFORE_SEGMENT_UNKNOWN']+=1
        else:missing[status]+=1
    ids=set(zip(d.publisher_id,d.instrument_id));a={}
    if len(d):
        a=dict(ts=d.ts.iloc[0],open=d.open.iloc[0],high=d.high.max(),low=d.low.min(),close=d.close.iloc[-1],volume=d.volume.sum(),publisher_id=d.publisher_id.iloc[0],instrument_id=d.instrument_id.iloc[0],session_vwap=d.session_vwap.iloc[-1])
    return v1.clean(dict(start=start,end=end,observed=len(d),expected=m,missing=dict(missing),sessions=sorted(sessions),identities=sorted(ids),complete=len(d)==m and end<=cutoff and len(sessions)==1 and len(ids)==1,ohlcv=a))

def last(d):return v1.clean(d.iloc[-1].to_dict()) if len(d) else {}

def audit(rows,alias,policy,tick,mult,expected,emit,step,cache,aggregation_step):
    raw=pd.DataFrame(rows);raw['ts']=pd.to_datetime(raw.ts,utc=True);validate(raw);root=alias.split('.')[0];c=Counter();c['segments']=1
    wall=raw.ts.dt.tz_convert('America/Chicago').dt.tz_localize(None);session=(wall-pd.Timedelta(hours=17)).dt.normalize()
    raw['pv']=(raw.high+raw.low+raw.close)/3*raw.volume;raw['session_vwap']=raw.groupby(session).pv.cumsum()/raw.groupby(session).volume.cumsum().replace(0,float('nan'))
    data=cache.prepare(rows)
    for m in v1.FRAMES:
        k=f'bucket/{m}/';utc=raw.ts.dt.floor(f'{m}min');local=wall.dt.floor(f'{m}min');counts=raw.groupby(utc).size();c[k+'observed']+=len(counts);c[k+'full_minute_count']+=int((counts==m).sum());c[k+'partial_minute_count']+=int((counts<m).sum());c[k+'missing_slots_in_observed_buckets']+=int((m-counts).sum());c[k+'replay_complete']+=len(data['pandas'][m]);c[k+'wall_key_collision']+=int(pd.DataFrame({'utc':utc,'wall':local}).drop_duplicates().groupby('wall').size().gt(1).sum())
        # Classify all missing slots in observed UTC buckets, not wholly absent buckets.
        for start in counts[counts<m].index:
            e=bucket_evidence(raw,m,start,raw.ts.iloc[-1]+pd.Timedelta(minutes=1),root)
            for reason,n in e['missing'].items():c[k+'missing/'+reason]+=n
        c[k+'session_split']+=int(pd.DataFrame({'utc':utc,'session':session}).drop_duplicates().groupby('utc').size().gt(1).sum())
    for i,row in enumerate(rows):
        if not row['eligible']:continue
        c['eligible']+=1;target=(alias,policy,pd.Timestamp(row['ts']).isoformat()) in expected
        if i%step and not target:continue
        c['evaluated']+=1;cutoff=raw.ts.iloc[i]+pd.Timedelta(minutes=1);views=views_at(data,cutoff)
        for p,fs in views.items():
            for m,d in fs.items():
                k=f'readiness/{p}/{m}/';c[k+'sampled']+=1;c[k+'absent']+=d.empty
                if d.empty:continue
                r=d.iloc[-1];c[k+'stale']+=cutoff-r.end>pd.Timedelta(minutes=m);c[k+'trend_ready']+=signals(r)[0]!='Unavailable'
                for f in v1.KEYS:c[k+'missing/'+f]+=number(r.get(f)) is None
        if not aggregation_step or not (c['evaluated']==1 or c['evaluated']%aggregation_step==0 or target):continue
        c['aggregation_sampled']+=1;prefix=raw.iloc[:i+1];prodviews={}
        for m in v1.FRAMES:
            k=f'aggregation/{m}/';prod=completed(prefix,m,cutoff);prodviews[m]=prod.iloc[-2:];a=last(prod);b=last(views['pandas'][m]);c[k+'compared']+=1
            c[k+'production_absent']+=not a;c[k+'replay_absent']+=not b;c[k+'production_trend_ready']+=bool(a) and signals(a)[0]!='Unavailable';c[k+'replay_trend_ready']+=bool(b) and signals(b)[0]!='Unavailable'
            c[k+'production_lt50']+=len(prod)<50;c[k+'replay_lt50']+=int(data['pandas'][m].end.searchsorted(cutoff,side='right'))<50
            for name,obj in [('production',a),('replay',b)]:
                for f in v1.KEYS:c[k+name+'/missing/'+f]+=number(obj.get(f)) is None
            ev={name:bucket_evidence(prefix,m,obj['ts'],cutoff,root) for name,obj in [('production',a),('replay',b)] if obj}
            for name,e in ev.items():
                c[k+name+'/partial']+=not e['complete']
                for reason,n in e['missing'].items():c[k+name+'/missing_minutes/'+reason]+=n
                if name=='replay' and not e['complete']:raise ValueError('replay incomplete bucket')
                mismatch=diff(a if name=='production' else b,e['ohlcv'],FIELDS[:9]);c[k+name+'/independent_ohlcv_vwap_difference']+=bool(mismatch)
            delta=diff(a,b);c[k+'different']+=bool(delta) or bool(a)!=bool(b)
            if delta or bool(a)!=bool(b):
                reason='ABSENT_SIDE' if not a or not b else 'DIFFERENT_TIMESTAMP' if a['ts']!=b['ts'] else 'SAME_TIMESTAMP_PARTIAL' if not ev['production']['complete'] else 'SAME_TIMESTAMP_VALUES'
                c[k+'reason/'+reason]+=1
                for f in delta:c[k+'different/'+f]+=1
                emit(dict(kind='aggregation',alias=alias,policy=policy,ts=row['ts'],minutes=m,reason=reason,differences=delta,evidence=ev,production_rows=len(prod),replay_rows=int(data['pandas'][m].end.searchsorted(cutoff,side='right'))))
        # Counterfactual readiness on the same prefix, not trading authorization.
        results={p:v1.decision(raw.iloc[:1],fs,cutoff,tick,mult) for p,fs in [('production',prodviews),('replay',views['pandas']),('legacy',views[PROFILES[1]])]}
        for p,rs in results.items():
            for s,r in rs.items():
                k=f'strategy/{p}/{s}/';c[k+'evaluated']+=1;c[k+'ready']+=r['coverage']==100;c[k+'qualified']+=qualified(r);c[k+'actionable']+=bool(r['actionable']);c[k+'reason/'+r['reason']]+=1
        for s in v1.STRATEGIES:
            a,b=results['production'][s],results['replay'][s];c[f'strategy/compare/{s}/different']+=a!=b
            if a!=b:emit(dict(kind='strategy',alias=alias,policy=policy,ts=row['ts'],strategy=s,production=a,replay=b))
    return c

def historical(conn,alias,expected,emit,step,cache,aggregation_step):
    f=types.FunctionType(old.historical.__code__,{**old.historical.__globals__,'audit':lambda *a:audit(*a,cache=cache,aggregation_step=aggregation_step)},old.historical.__name__)
    return f(conn,alias,expected,emit,step)
