import pandas as pd
from .futures_analysis import analyze

def aggregate(d,minutes=1):
    d=d.copy(); d['ts']=pd.to_datetime(d.ts,utc=True); d=d.sort_values('ts')
    if d.empty: return d
    # Separate contracts and CME-style 17:00 Chicago session boundaries.
    local=d.ts.dt.tz_convert('America/Chicago'); wall=local.dt.tz_localize(None)
    d['session']=(wall-pd.Timedelta(hours=17)).dt.normalize()
    d['segment']=d[['publisher_id','instrument_id']].ne(d[['publisher_id','instrument_id']].shift()).any(axis=1).cumsum()
    d['pv']=(d.high+d.low+d.close)/3*d.volume
    groups=['segment','session']; g=d.groupby(groups)
    d['session_vwap']=g.pv.cumsum()/g.volume.cumsum().replace(0,float('nan'))
    d['bucket']=d.session+pd.Timedelta(hours=17)+((wall-d.session-pd.Timedelta(hours=17)).dt.total_seconds()//(minutes*60)).astype(int)*pd.Timedelta(minutes=minutes)
    out=d.groupby(['segment','session','bucket'],sort=True).agg(ts=('ts','first'),publisher_id=('publisher_id','first'),instrument_id=('instrument_id','first'),open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),session_vwap=('session_vwap','last')).reset_index(drop=True)
    return analyze(out)
