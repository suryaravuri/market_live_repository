import pandas as pd
import sqlite3
from .futures_store import DB

def read_table(name,db=DB):
    if name not in ('contract_definitions','statistics_events'): raise ValueError(name)
    with sqlite3.connect(db) as c: return pd.read_sql_query('SELECT * FROM '+name,c)

def definitions(d):
    d=d.sort_values('ts_recv').drop_duplicates(['symbol','publisher_id','instrument_id'],keep='last').copy()
    d['tick_value']=d.min_price_increment*d.unit_of_measure_qty
    return d

def daily(s):
    keys=['symbol','publisher_id','instrument_id','ts_ref','stat_type']
    s=s.dropna(subset=['ts_ref']).sort_values('ts_recv').drop_duplicates(keys,keep='last')
    s=s[s.update_action==1].copy()
    s['value']=s.price.where(s.stat_type==3,s.quantity)
    p=s.pivot(index=keys[:-1],columns='stat_type',values='value').rename(columns={3:'settlement',6:'cleared_volume',9:'open_interest'}).reset_index()
    for k in ['settlement','cleared_volume','open_interest']:
        if k not in p: p[k]=float('nan')
    flags=s[s.stat_type==3][keys[:-1]+['stat_flags']]
    p=p.merge(flags,on=keys[:-1],how='left').sort_values(keys[:-1])
    p['report_date']=pd.to_datetime(p.ts_ref,utc=True)
    g=p.groupby(keys[:3]); prev=g.report_date.shift()
    adjacent=(p.report_date-prev).dt.days.eq(1) | ((p.report_date.dt.weekday==0)&((p.report_date-prev).dt.days==3))
    p['oi_change']=g.open_interest.diff().where(adjacent)
    p['settlement_change_pct']=(g.settlement.pct_change(fill_method=None)*100).where(adjacent)
    p['positioning']='Unavailable'
    for a,b,label in [(1,1,'Possible long buildup'),(-1,1,'Possible short buildup'),(1,-1,'Possible short covering'),(-1,-1,'Possible long unwinding')]:
        p.loc[(p.settlement_change_pct*a>0)&(p.oi_change*b>0),'positioning']=label
    return p
