"""Versioned observed-bar contract; no fills or trading actions."""
import math,json,hashlib
from collections import deque
from datetime import datetime
PROFILES=('legacy-ewm-v1','canonical-sma-v1')
class Average:
    def __init__(self,n,a,profile): self.n=n;self.a=a;self.profile=profile;self.count=0;self.total=0.;self.value=None
    def update(self,x):
        self.count+=1
        if self.profile==PROFILES[0]: self.value=x if self.value is None else (1-self.a)*self.value+self.a*x
        elif self.count<=self.n:
            self.total+=x
            if self.count==self.n:self.value=self.total/self.n
        else:self.value+=self.a*(x-self.value)
        return self.value if self.count>=self.n else None
class Engine:
    def __init__(self,profile=PROFILES[0]):
        if profile not in PROFILES:raise ValueError('profile')
        self.profile=profile;self.last=None;self.identity=None;self.session=None;self.reset()
    def reset(self):
        self.av={str(n):Average(n,2/(n+1),self.profile) for n in (9,12,20,26,50,200)}
        self.av.update({k:Average(n,a,self.profile) for k,n,a in [('gain',14,1/14),('loss',14,1/14),('atr',14,1/14),('signal',9,.2)]});self.prev=None;self.window=deque(maxlen=20);self.pv=0.;self.vol=0.;self.session=None
    def update(self,b,*,session=None,resets=()):
        t=datetime.fromisoformat(str(b['ts']).replace('Z','+00:00'))
        if t.tzinfo is None or (self.last is not None and t<=datetime.fromisoformat(self.last)):raise ValueError('nonmonotonic or naive timestamp')
        ident=[int(b['publisher_id']),int(b['instrument_id'])];o,h,l,c,v=(float(b[k]) for k in ('open','high','low','close','volume'))
        if not all(map(math.isfinite,(o,h,l,c,v))) or not l<=min(o,c)<=max(o,c)<=h or v<0:raise ValueError('invalid candle')
        if ident!=self.identity or resets:self.reset()
        self.identity=ident;self.last=t.isoformat()
        if 'INVALID_BAR' in resets:return {}
        if session!=self.session:self.pv=self.vol=0.;self.session=session
        self.pv+=(h+l+c)/3*v;self.vol+=v
        r={'ema'+k:a.update(c) for k,a in self.av.items() if k.isdigit()};p=self.prev;self.prev=c
        r['atr']=self.av['atr'].update(h-l if p is None else max(h-l,abs(h-p),abs(l-p)));r['rsi']=None
        if p is not None:
            g=self.av['gain'].update(max(c-p,0));d=self.av['loss'].update(max(p-c,0))
            if g is not None:r['rsi']=50. if g==d==0 else 100. if d==0 else 100-100/(1+g/d)
        r['macd']=None if r['ema26'] is None else r['ema12']-r['ema26'];r['macd_signal']=None if r['macd'] is None else self.av['signal'].update(r['macd']);r['macd_histogram']=None if r['macd_signal'] is None else r['macd']-r['macd_signal']
        r.update(support=None,resistance=None,relative_volume=None,bb_upper=None,bb_lower=None,bb_middle=None,vwap=self.pv/self.vol if session is not None and self.vol else None)
        if len(self.window)==20:
            r['support']=min(x[1] for x in self.window);r['resistance']=max(x[0] for x in self.window);avg=sum(x[3] for x in self.window)/20;r['relative_volume']=v/avg if avg else None
        self.window.append((h,l,c,v))
        if len(self.window)==20:
            m=math.fsum(x[2] for x in self.window)/20;s=math.sqrt(math.fsum((x[2]-m)**2 for x in self.window)/20);r.update(bb_middle=m,bb_upper=m+2*s,bb_lower=m-2*s)
        if any(x is not None and not math.isfinite(x) for x in r.values()):raise ValueError('nonfinite indicator')
        return r
    def checkpoint(self):
        d=dict(self.__dict__);d['av']={k:vars(a) for k,a in self.av.items()};d['window']=list(self.window);payload=json.dumps(d,sort_keys=True,allow_nan=False);return {'version':1,'payload':payload,'sha256':hashlib.sha256(payload.encode()).hexdigest()}
    @classmethod
    def restore(cls,record):
        p=record['payload']
        if record['version']!=1 or hashlib.sha256(p.encode()).hexdigest()!=record['sha256']:raise ValueError('checkpoint integrity')
        d=json.loads(p);e=cls(d['profile']);e.__dict__.update(d);e.window=deque(d['window'],maxlen=20);e.av={}
        for k,v in d['av'].items():a=Average(v['n'],v['a'],v['profile']);a.__dict__.update(v);e.av[k]=a
        return e

def batch(rows,profile=PROFILES[0]):
    e=Engine(profile);return [e.update(b,session=b.get('session'),resets=b.get('resets',())) for b in rows]
