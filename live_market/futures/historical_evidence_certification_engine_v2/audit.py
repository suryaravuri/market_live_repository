from collections import Counter
from datetime import timedelta
from .registry import utc,missing_class
from ..session_calendar_engine_v2.schedule import resolve
START='2025-12-01T00:00:00Z'; END='2026-12-05T00:00:00Z'

def inventory(rows,alias,emit):
    root=alias.split('.')[0]; c=Counter(); prev=None; start=utc(START); end=utc(END); minute=timedelta(minutes=1)
    def gap(a,b,kind):
        if a>=b:return
        counts=Counter(); t=a
        while t<b:
            status=resolve(root,t)[1]; counts[missing_class(status,kind=='ROLLOVER')]+=1;t+=minute
        c['gap_events']+=1;c['missing_minutes']+=sum(counts.values());c.update(counts)
        emit(dict(kind=kind,alias=alias,start=a.isoformat(),end=b.isoformat(),counts=dict(counts)))
    for r in rows:
        t=utc(r['ts']); ident=(r['publisher_id'],r['instrument_id'])
        if t.second or t.microsecond or not start<=t<end:raise ValueError('invalid minute')
        if prev and t<=prev[0]:raise ValueError('duplicate or unordered minute')
        if prev:
            roll=ident!=prev[1];c['rollovers']+=roll;gap(prev[0]+minute,t,'ROLLOVER' if roll else 'INTERIOR')
        else:gap(start,t,'LEADING')
        c['bars']+=1
        if resolve(root,t)[1]=='PROVISIONAL_CLOSED':
            c['observed_closed']+=1;emit(dict(kind='OBSERVED_CLOSED',alias=alias,ts=t.isoformat(),identity=ident))
        prev=(t,ident)
    gap(prev[0]+minute if prev else start,end,'TRAILING' if prev else 'EMPTY')
    return dict(c)
