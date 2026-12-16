import pandas as pd

def analyze(df):
    if df.empty: return df.copy()
    d=df.sort_values('ts').copy()
    # Never mix indicators across contract transitions.
    segment=d[['publisher_id','instrument_id']].ne(d[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    out=[]
    for _,g in d.groupby(segment):
        g=g.copy(); c=g.close
        for n in (9,20,50,200): g[f'ema{n}']=c.ewm(span=n,adjust=False,min_periods=n).mean()
        delta=c.diff(); gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        g['rsi']=100-100/(1+gain/loss); g.loc[(gain==0)&(loss==0),'rsi']=50
        g['macd']=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
        g['macd_signal']=g.macd.ewm(span=9,adjust=False,min_periods=9).mean()
        tr=pd.concat([g.high-g.low,(g.high-c.shift()).abs(),(g.low-c.shift()).abs()],axis=1).max(axis=1)
        g['atr']=tr.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        g['support']=g.low.shift().rolling(20).min(); g['resistance']=g.high.shift().rolling(20).max()
        g['relative_volume']=g.volume/g.volume.shift().rolling(20).mean().replace(0,float('nan'))
        mean=c.rolling(20).mean(); sd=c.rolling(20).std(ddof=0); g['bb_upper']=mean+2*sd; g['bb_lower']=mean-2*sd
        out.append(g)
    return pd.concat(out)
