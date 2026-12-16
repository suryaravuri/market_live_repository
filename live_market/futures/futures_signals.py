import math

def number(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):
        return None

def signals(r):
    n={k:number(r.get(k)) for k in ('close','ema20','ema50','rsi','support','resistance','relative_volume','session_vwap')}
    c,e,f=n['close'],n['ema20'],n['ema50']
    trend='Unavailable' if None in (c,e,f) else 'Bullish' if c>e>f else 'Bearish' if c<e<f else 'Sideways'
    out=[]
    for k,fn,label in [('rsi',lambda x:x>=70,'RSI_OVERBOUGHT'),('rsi',lambda x:x<=30,'RSI_OVERSOLD'),('relative_volume',lambda x:x>=2,'HIGH_RELATIVE_VOLUME'),('resistance',lambda x:c is not None and c>x,'ABOVE_RESISTANCE'),('support',lambda x:c is not None and c<x,'BELOW_SUPPORT'),('session_vwap',lambda x:c is not None and c>x,'ABOVE_APPROX_VWAP'),('session_vwap',lambda x:c is not None and c<x,'BELOW_APPROX_VWAP')]:
        if n[k] is not None and fn(n[k]): out.append(label)
    return trend,out,n
