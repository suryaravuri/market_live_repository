"""Independent batch legacy-EWM reference; shifted population variance, not streaming code."""
import math
from decimal import Decimal, localcontext
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from . import TOLERANCE

FIELDS = tuple('ema9 ema12 ema20 ema26 ema50 ema200 rsi atr macd macd_signal macd_histogram support resistance relative_volume bb_middle bb_upper bb_lower vwap'.split())
BB = ('bb_middle','bb_upper','bb_lower')
PRICE = frozenset(FIELDS)-{'rsi','relative_volume'}
PERIODS=(9,12,20,26,50,200)

def decimal_bands(values):
    """80-digit arithmetic on exact binary input floats (quarter-tick ES is exact)."""
    with localcontext() as ctx:
        ctx.prec=80
        x=[Decimal.from_float(float(v)) for v in values]
        if len(x)!=20: raise ValueError('20 closes required')
        mean=sum(x)/20
        sd=(sum((v-mean)**2 for v in x)/20).sqrt()
        return mean,mean+2*sd,mean-2*sd

def stable_bands(values):
    """Vectorized, independent two-pass centered variance; population ddof=0."""
    x=np.asarray(values,dtype=np.float64)
    if not np.isfinite(x).all(): raise ValueError('nonfinite close')
    out=np.full((len(x),3),np.nan)
    if len(x)>=20:
        w=sliding_window_view(x,20)
        anchor=w[:,0]
        z=w-anchor[:,None]
        mu=z.mean(axis=1)
        sd=np.sqrt(np.mean((z-mu[:,None])**2,axis=1))
        out[19:]=anchor[:,None]+np.column_stack((mu,mu+2*sd,mu-2*sd))
    return out

def independent_vwap(high,low,close,volume,group):
    """Compensated cumulative sums, independent of pandas and Engine.reset()."""
    out=np.full(len(close),np.nan); old=None
    pv=vol=err=0.
    for i,(h,l,c,v,g) in enumerate(zip(high,low,close,volume,group)):
        if g!=old: pv=vol=err=0.;old=g
        term=(float(h)+float(l)+float(c))/3*float(v)
        y=term-err; n=pv+y;err=(n-pv)-y;pv=n;vol+=float(v)
        if vol:out[i]=pv/vol
    return out

def batch(rows,reset):
    """Return stable and original-formula Pandas arrays on IDENTICAL reset slices."""
    n=len(rows)
    s={k:np.full(n,np.nan) for k in FIELDS}; p={k:np.full(n,np.nan) for k in BB}
    if not n:return pd.DataFrame(s),pd.DataFrame({**s,**p})
    if len(reset)!=n or not reset[0]:raise ValueError('reset vector must begin with reset')
    starts=np.flatnonzero(reset); ends=np.r_[starts[1:],n]
    o,h,l,c,v=(rows[k].to_numpy(dtype=float) for k in ('open','high','low','close','volume'))
    for a,b in zip(starts,ends):
        k=b-a
        # No non-VWAP indicator is defined before 9 bars.
        if k<9:continue
        close=pd.Series(c[a:b]); high=pd.Series(h[a:b]); low=pd.Series(l[a:b]); vol=pd.Series(v[a:b])
        def put(name,values):s[name][a:b]=values
        for period in PERIODS:
            if k>=period:put('ema'+str(period),close.ewm(span=period,adjust=False,min_periods=period).mean())
        if k>=14:
            delta=close.diff()
            gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
            loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
            rsi=100-100/(1+gain/loss);rsi[(gain==0)&(loss==0)]=50
            put('rsi',rsi)
            tr=pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
            put('atr',tr.ewm(alpha=1/14,adjust=False,min_periods=14).mean())
        if k>=26:
            macd=s['ema12'][a:b]-s['ema26'][a:b];put('macd',macd)
            sig=pd.Series(macd).ewm(span=9,adjust=False,min_periods=9).mean()
            put('macd_signal',sig);put('macd_histogram',macd-sig.to_numpy())
        if k>=20:
            stable=stable_bands(close)
            mean=close.rolling(20).mean();sd=close.rolling(20).std(ddof=0)
            for i,f in enumerate(BB):put(f,stable[:,i])
            for f,val in zip(BB,(mean,mean+2*sd,mean-2*sd)):p[f][a:b]=val
        if k>=21:
            put('support',low.shift().rolling(20).min());put('resistance',high.shift().rolling(20).max())
            put('relative_volume',vol/vol.shift().rolling(20).mean().replace(0,np.nan))
    # Engine's bar-typical-price VWAP is reset at both session AND indicator reset.
    session=rows.session.to_numpy();groups=np.cumsum(np.asarray(reset)|np.r_[True,session[1:]!=session[:-1]])
    s['vwap']=independent_vwap(h,l,c,v,groups)
    return pd.DataFrame(s),pd.DataFrame({**s,**p})

def adjudicate(window,field,values):
    ref=decimal_bands(window)[BB.index(field)]
    with localcontext() as ctx:
        ctx.prec=80
        errors={k:str(abs(Decimal.from_float(float(v))-ref)) if v is not None else None for k,v in values.items()}
        verdict={k:None if e is None else Decimal(e)<=Decimal('0.00000001') for k,e in errors.items()}
    return dict(window=list(map(float,window)),decimal_reference=str(ref),decimal_absolute_errors=errors,decimal_within_tolerance=verdict)
