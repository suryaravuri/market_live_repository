import math,hashlib,inspect
from collections import defaultdict
from .engine import Engine,PROFILES,batch
KEYS='ema9 ema20 ema50 ema200 rsi atr macd macd_signal support resistance relative_volume bb_upper bb_lower'.split()
CORE=KEYS[:8]
class Metrics:
    def __init__(self):self.data=defaultdict(lambda:dict(compared=0,mismatches=0,readiness_mismatch=0,max_abs_error=0.))
    def add(self,a,b,keys):
        for k in keys:
            x,y=a.get(k),b.get(k);m=self.data[k];x=None if x is None or math.isnan(x) else x;y=None if y is None or math.isnan(y) else y
            if (x is None)!=(y is None):m['readiness_mismatch']+=1
            elif x is not None:
                if not math.isfinite(x) or not math.isfinite(y):raise ValueError('nonfinite comparison')
                d=abs(x-y);m['compared']+=1;m['max_abs_error']=max(m['max_abs_error'],d);m['mismatches']+=d>1e-8
    def passed(self):return bool(self.data) and all(m['compared'] and not m['mismatches'] and not m['readiness_mismatch'] for m in self.data.values())
def legacy(rows):
    import pandas as pd
    from ..futures_analysis import analyze
    return analyze(pd.DataFrame(rows)).to_dict('records')
def canonical(rows):
    from ..historical_certification_engine.indicators import Indicators
    e=Indicators();prev=None
    for b in rows:
        ident=(b['publisher_id'],b['instrument_id'])
        if ident!=prev:e=Indicators();prev=ident
        v=e.update(b['high'],b['low'],b['close']);yield {**{'ema'+str(n):v['ema'][n] for n in (9,20,50,200)},'rsi':v['rsi'],'atr':v['atr'],'macd':v['macd'],'macd_signal':v['signal']}
def signal(v):
    # Diagnostic threshold proxy, not existing strategy execution.
    if any(v.get(k) is None for k in ('ema20','ema50','rsi','macd','macd_signal')):return 'NOT_READY'
    return 'UP' if v['ema20']>v['ema50'] and v['rsi']>50 and v['macd']>v['macd_signal'] else 'DOWN' if v['ema20']<v['ema50'] and v['rsi']<50 and v['macd']<v['macd_signal'] else 'NEUTRAL'
def compare(rows):
    a,b=(batch(rows,p) for p in PROFILES);m,n,d=Metrics(),Metrics(),Metrics();impact=defaultdict(int)
    for x,y,z,w in zip(a,b,legacy(rows),canonical(rows),strict=True):
        m.add(x,z,KEYS);n.add(y,w,CORE);d.add(x,y,CORE);impact[signal(x)+'->'+signal(y)]+=1
    return dict(legacy=dict(m.data),canonical=dict(n.data),cross_profile=dict(d.data),legacy_pass=m.passed(),canonical_pass=n.passed(),signal_proxy=dict(impact))
def vectors(name):
    from datetime import datetime,timedelta,timezone
    for i in range(420):
        c=100 if name=='flat' else 100+i*.1 if name=='rising' else 100-i*.1 if name=='falling' else 100+math.sin(i*.17)*3+i*.02
        yield dict(ts=(datetime(2026,1,5,tzinfo=timezone.utc)+timedelta(minutes=i+(3 if name=='gap' and i>=210 else 0))).isoformat(),publisher_id=1,instrument_id=2 if name=='rollover' and i>=210 else 1,open=c,high=c+1,low=c-1,close=c,volume=1,session='test')
