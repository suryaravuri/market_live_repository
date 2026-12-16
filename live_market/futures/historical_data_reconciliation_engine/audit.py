"""Canonical candle comparison; no writes to either database."""
import hashlib,json,math,re
from collections import Counter
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
FIELDS=('alias','ts','publisher_id','instrument_id','open','high','low','close','volume')
START='2025-12-01T00:00:00Z'; END='2026-12-05T00:00:00Z'
BLOCKED=dict(dataset_accepted=False,historical_verified=False,production_equivalence=False,financial_backtest='BLOCKED')
def utc(s):
    t=datetime.fromisoformat(str(s).replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('naive timestamp')
    return t.astimezone(timezone.utc)
def canonical(r):
    s=str(r['ts']); t=utc(s)
    if t.second or t.microsecond or re.search(r'\.\d*[1-9]\d*(?:Z|[+-]\d\d:\d\d)$',s): raise ValueError('not minute aligned')
    ints=[]
    for k in ('publisher_id','instrument_id','volume'):
        v=int(r[k]);
        if v<0 or float(r[k])!=v: raise ValueError('invalid integer')
        ints.append(v)
    p=[float(r[k]) for k in FIELDS[4:8]]
    if not all(map(math.isfinite,p)) or p[1]<max(p) or p[2]>min(p): raise ValueError('invalid OHLC')
    return (str(r['alias']),t.isoformat(),*ints[:2],*(x.hex() for x in p),ints[2])
def index(rows):
    out={}
    for r in rows:
        v=canonical(r); k=v[:4]
        if k in out: raise ValueError('duplicate canonical key')
        out[k]=v[4:]
    return out
def fingerprint(d):
    h=hashlib.sha256(b'canonical-candle-v1\n')
    for k in sorted(d): h.update((json.dumps(k+d[k],separators=(',',':'))+'\n').encode())
    return h.hexdigest()
def compare(left,right,emit=lambda r:None):
    c=Counter()
    for k in sorted(left.keys()|right.keys()):
        a,b=left.get(k),right.get(k)
        kind='extra_right' if a is None else 'missing_right' if b is None else 'modified' if a!=b else 'equal'
        c[kind]+=1
        if kind!='equal':emit(dict(kind=kind,key=k,left=a,right=b,fields=[f for f,x,y in zip(FIELDS[4:],a or (),b or ()) if x!=y]))
    return dict(counts=dict(c),left_rows=len(left),right_rows=len(right),left_sha256=fingerprint(left),right_sha256=fingerprint(right),equal=left==right)
def minute_map(d):
    out={}
    for k in d:
        if k[1] in out: raise ValueError('multiple identities at minute')
        out[k[1]]=k[2:]
    return out
def hourly(d,alias,resolve):
    m=minute_map(d); counts=Counter(); t=utc(START); end=utc(END); zone=ZoneInfo('America/Chicago')
    while t<end:
        if resolve(alias.split('.')[0],t)[1]=='PROVISIONAL_OPEN':
            h=t.astimezone(zone).strftime('%H'); counts[h,'open']+=1;counts[h,'observed' if t.isoformat() in m else 'missing']+=1
        t+=timedelta(minutes=1)
    return {h:dict(open=counts[h,'open'],observed=counts[h,'observed'],missing=counts[h,'missing'],gap_rate=counts[h,'missing']/counts[h,'open'] if counts[h,'open'] else None) for h in (f'{i:02}' for i in range(24))}
def synchronized(a,b,resolve):
    a,b=minute_map(a),minute_map(b); c=Counter();t=utc(START)
    while t<utc(END):
        if all(resolve(root,t)[1]=='PROVISIONAL_OPEN' for root in ('MNG','NG')):
            s=t.isoformat();c[('both' if s in a and s in b else 'mng_only' if s in a else 'ng_only' if s in b else 'neither')]+=1
        t+=timedelta(minutes=1)
    return dict(c)
def registry_status(approvals,conflicts,candidate_minutes):
    return dict(registry_has_approvals=bool(approvals),registry_conflict_free=conflicts==0,approved_closure_candidate_minutes=candidate_minutes,verified_closure_minutes=0,historical_coverage_verified=False,closure_certification_ready=False)
