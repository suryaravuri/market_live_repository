"""Conservative research replay. All timestamps are UTC nanosecond strings."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from ..validation.rules_v2 import stamp, spec

def dt(s):
    return datetime.fromisoformat(stamp(s)[:19]).replace(tzinfo=timezone.utc)

def end_bar(s):
    return (dt(s)+timedelta(minutes=1)).isoformat()

def available(row):
    return max(stamp(row['ts_recv']),stamp(row['ts_event']))

class Timeline:
    def __init__(self, rows):
        self.rows=iter(sorted(rows,key=available)); self.pending=next(self.rows,None)
        self.state={}; self.conflicts=set(); self.clock=''; self.invalid=False
    def advance(self, cutoff):
        t=stamp(cutoff)
        if t<self.clock: raise ValueError('Clock moved backwards')
        self.clock=t
        while self.pending is not None and available(self.pending)<=t:
            r=self.pending; self.pending=next(self.rows,None)
            try:
                ref=stamp(r['ts_ref']); a=available(r); seq=r['sequence']; action=r['action']; value=r['value']
                if ref>a or seq is None or action not in ('NEW','DELETE') or (action=='NEW' and (value is None or not Decimal(str(value)).is_finite() or (r['kind']=='OPEN_INTEREST' and value<0))): raise ValueError('Invalid event')
                key=(r['kind'],ref); order=(a,seq); old=self.state.get(key)
                if old and old[0]==order and old[1:]!=(action,value): self.conflicts.add(key)
                elif not old or order>old[0]: self.state[key]=(order,action,value); self.conflicts.discard(key)
            except (ValueError,TypeError,ArithmeticError): self.invalid=True
    def latest(self, kind, max_age_hours):
        keys=[k for k,v in self.state.items() if k[0]==kind and (v[1]=='NEW' or k in self.conflicts)]
        if self.invalid: return {'status':'INVALID_HISTORY'}
        if not keys:return {'status':'UNAVAILABLE'}
        k=max(keys); v=self.state[k]
        if k in self.conflicts:return {'status':'AMBIGUOUS'}
        age=(datetime.fromisoformat(self.clock[:19])-datetime.fromisoformat(k[1][:19])).total_seconds()/3600
        return {'status':'STALE' if age>max_age_hours else 'AVAILABLE','value':v[2] if age<=max_age_hours else None,'reference':k[1],'age_hours':age}

class Definitions:
    def __init__(self, rows):
        self.rows=iter(sorted(rows,key=available)); self.pending=next(self.rows,None); self.current=[]; self.clock=''
    def at(self, alias, cutoff):
        t=stamp(cutoff)
        if t<self.clock:raise ValueError('Clock moved backwards')
        self.clock=t
        while self.pending is not None and available(self.pending)<=t:
            r=self.pending; self.pending=next(self.rows,None)
            if not self.current or available(r)>available(self.current[0]):self.current=[]
            self.current.append(r)
        if not self.current:return {'status':'UNAVAILABLE'}
        try:
            results=[]
            for r in self.current:
                if r['security_update_action'] not in ('A','M','ADD','MODIFY') or not stamp(r['activation'])<=t<stamp(r['expiration']):raise ValueError('Lifecycle/action')
                results.append(spec(alias,*[r[k] for k in ('asset','exchange','currency','unit_of_measure','unit_of_measure_qty','min_price_increment','contract_multiplier')]))
            if any(x!=results[0] for x in results):raise ValueError('Ambiguous definition')
            return {'status':'CANDIDATE',**results[0]}
        except (ValueError,TypeError,ArithmeticError):return {'status':'BLOCKED'}

class Rollover:
    def __init__(self):self.last={}
    def observe(self, alias, identity, ts):
        t=stamp(ts); old=self.last.get(alias)
        if old and t<=old[1]:raise ValueError('Overlapping or unordered alias bars')
        self.last[alias]=(identity,t)
        return bool(old and old[0]!=identity)
