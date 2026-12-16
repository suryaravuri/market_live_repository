import pandas as pd
from ..unified_indicator_engine.validation import legacy,canonical
from .precision import decimal_reference
KEYS='ema9 ema12 ema20 ema26 ema50 ema200 rsi atr macd macd_signal macd_histogram support resistance relative_volume bb_middle bb_upper bb_lower vwap'.split()
def references(rows):
    d=pd.DataFrame(rows); c=d.close; a=legacy(rows); b=list(canonical(rows)); prev=None; pv=vol=0.
    for n in (12,26):
        d['ema'+str(n)]=c.ewm(span=n,adjust=False,min_periods=n).mean()
    from ..historical_certification_engine.indicators import Indicators
    e=Indicators()
    for i,r in enumerate(rows):
        v=e.update(r['high'],r['low'],r['close']); a[i].update(ema12=d.ema12.iloc[i],ema26=d.ema26.iloc[i]);b[i].update(ema12=v['ema'][12],ema26=v['ema'][26]);
        if r['session']!=prev:pv=vol=0.;prev=r['session']
        pv+=(r['high']+r['low']+r['close'])/3*r['volume'];vol+=r['volume']
        for x in (a[i],b[i]):
            x['macd_histogram']=None if x['macd_signal'] is None else x['macd']-x['macd_signal'];x['vwap']=pv/vol if prev is not None and vol else None
        for k in ('support','resistance','relative_volume'):b[i][k]=a[i][k]
        bb=decimal_reference(c.iloc[i-19:i+1]) if i>=19 else (None,)*3
        a[i]['pandas_bb_upper']=a[i]['bb_upper'];a[i]['pandas_bb_lower']=a[i]['bb_lower']
        for x in (a[i],b[i]):x.update(zip(('bb_middle','bb_upper','bb_lower'),bb))
    return a,b
