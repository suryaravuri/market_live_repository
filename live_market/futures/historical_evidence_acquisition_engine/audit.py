from collections import Counter
from datetime import timedelta
from zoneinfo import ZoneInfo
from ..historical_evidence_certification_engine_v2.audit import inventory
from ..historical_evidence_certification_engine_v2.registry import utc
from ..session_calendar_engine_v2.schedule import resolve
from .registry import closed

def audit(rows,alias,approved,emit):
    root=alias.split('.')[0]; counts=Counter(); observed=set(); prev=None
    def stream():
        nonlocal prev
        for r in rows:
            t=utc(r['ts']); ident=(r['publisher_id'],r['instrument_id']); observed.add(t)
            if prev and prev[1]==ident:
                x=prev[0]+timedelta(minutes=1)
                while x<t:
                    if resolve(root,x)[1]=='PROVISIONAL_OPEN':
                        local=x.astimezone(ZoneInfo('America/Chicago')); counts[f'{local:%Y-%m}/{local:%H}/{ident[0]}:{ident[1]}']+=1
                    x+=timedelta(minutes=1)
            prev=t,ident; yield r
    verified=0; conflicts=0
    def event(r):
        nonlocal verified,conflicts
        if 'start' in r and r['kind']!='ROLLOVER' and closed(approved,root,utc(r['start']),utc(r['end'])):
            r['approved_closure_candidate']=True; verified+=sum(r['counts'].values())
        emit(r)
    result=inventory(stream(),alias,event)
    for t in observed:
        if closed(approved,root,t,t+timedelta(minutes=1)): conflicts+=1
    return dict(inventory=result,open_gap_month_hour_identity=dict(counts),approved_closure_candidate_minutes=verified,observed_approval_conflicts=conflicts,closure_usable=conflicts==0)
