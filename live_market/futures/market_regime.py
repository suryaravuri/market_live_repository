import numpy as np
import pandas as pd
from .regime_config import *

def wilder(s,n):
    s=s.astype(float); out=pd.Series(np.nan,index=s.index); seed=[]; prev=None
    for i,v in enumerate(s):
        if not np.isfinite(v): seed=[]; prev=None; continue
        if prev is None:
            seed.append(v)
            if len(seed)<n: continue
            prev=sum(seed)/n
        else: prev=(prev*(n-1)+v)/n
        out.iloc[i]=prev
    return out

def classify(d):
    d=d.copy().reset_index(drop=True)
    h,l,c=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    up=h.diff(); down=-l.diff(); n=ADX_PERIOD
    atr=wilder(tr,n); den=atr.replace(0,np.nan)
    d['regime_atr']=atr
    d['plus_di']=100*wilder(up.where((up>down)&(up>0),0),n)/den
    d['minus_di']=100*wilder(down.where((down>up)&(down>0),0),n)/den
    total=d.plus_di+d.minus_di
    dx=100*(d.plus_di-d.minus_di).abs()/total.replace(0,np.nan)
    dx=dx.mask(total==0,0); d['adx']=wilder(dx,n)
    d['ema20_slope']=d.ema20.diff(5); d['ema50_slope']=d.ema50.diff(5)
    d['ema_separation']=(d.ema20-d.ema50)/den
    d['bandwidth']=(d.bb_upper-d.bb_lower)/c.abs().replace(0,np.nan)
    d['atr_percentile']=atr.rolling(VOL_WINDOW+1).apply(lambda x: 100*np.mean(x[:-1]<x[-1])+50*np.mean(x[:-1]==x[-1]),raw=True)
    d['volatility']=np.select([d.atr_percentile<20,d.atr_percentile>80,d.atr_percentile.notna()],['LOW','HIGH','NORMAL'],default='UNAVAILABLE')
    ready=d[['adx','ema20','ema50','ema20_slope','ema50_slope']].notna().all(axis=1)
    bull=(d.adx>=ADX_TREND)&(d.plus_di>d.minus_di)&(d.ema20>d.ema50)&(d.ema20_slope>0)&(d.ema50_slope>0)
    bear=(d.adx>=ADX_TREND)&(d.minus_di>d.plus_di)&(d.ema20<d.ema50)&(d.ema20_slope<0)&(d.ema50_slope<0)
    d['regime']=np.select([~ready,bull,bear,d.adx<ADX_WEAK],['UNAVAILABLE','BULLISH','BEARISH','RANGING'],default='TRANSITIONAL')
    return d

def allowed(mode,direction,row):
    if mode=='baseline': return True
    if row is None or row.regime!=('BULLISH' if direction==1 else 'BEARISH'): return False
    return mode=='trend' or row.volatility=='NORMAL'
