import sqlite3
from pathlib import Path
import pandas as pd
from .futures_config import SYMBOL_MAPPING,FUTURES_GROUPS,FUTURES_NAMES
from .futures_analytics import daily,definitions
from .futures_timeframes import aggregate
from .futures_signals import signals,number
from .futures_alerts import expiry_alert
from .futures_trade_signals import evaluate_all

def scan(db,as_of):
    groups={s:g for g,items in FUTURES_GROUPS.items() for s in items}
    rows=[]; unavailable=[]
    with sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True) as c:
        c.execute('BEGIN')
        defs=definitions(pd.read_sql_query('SELECT * FROM contract_definitions',c))
        stats=daily(pd.read_sql_query('SELECT * FROM statistics_events',c))
        for alias,symbol in SYMBOL_MAPPING.items():
            raw=pd.read_sql_query('SELECT * FROM candles WHERE alias=? ORDER BY ts',c,params=(alias,))
            if raw.empty:
                unavailable.append(alias); continue
            raw['ts']=pd.to_datetime(raw.ts,utc=True)
            if raw.ts.duplicated().any():
                unavailable.append(alias); continue
            r=aggregate(raw,1).iloc[-1]
            trend,flags,n=signals(r)
            def match(d): return d[(d.symbol==alias)&(d.publisher_id==r.publisher_id)&(d.instrument_id==r.instrument_id)]
            m=match(defs); s=match(stats).sort_values('report_date')
            meta=m.iloc[-1] if len(m) else {}; stat=s.iloc[-1] if len(s) else {}
            days,alert=expiry_alert(meta.get('expiration'),as_of)
            if alert: flags.append(alert)
            frames={}
            for minutes in (1,5,15,60):
                bars=aggregate(raw,minutes)
                last=bars.iloc[-1]
                t,f,values=signals(last)
                frames[str(minutes)]=dict(trend=t,signals=f,bar_timestamp=last.ts.isoformat(),may_be_partial=True,**values)
            cutoff=min(as_of,raw.ts.max()+pd.Timedelta(minutes=1))
            setups=evaluate_all(raw,cutoff,number(meta.get("min_price_increment")),number(meta.get("unit_of_measure_qty")))
            rows.append(dict(trade_setup=setups[0],strategy_setups=setups,timeframes=frames,alias=alias,symbol=symbol,name=FUTURES_NAMES[symbol],group=groups[symbol],contract=meta.get('raw_symbol'),instrument_id=int(r.instrument_id),publisher_id=int(r.publisher_id),candle_timestamp=r.ts.isoformat(),trend=trend,signals=flags,**n,report_date=str(stat.get('report_date')) if len(s) else None,settlement=number(stat.get('settlement')),settlement_change_pct=number(stat.get('settlement_change_pct')),open_interest=number(stat.get('open_interest')),oi_change=number(stat.get('oi_change')),positioning=stat.get('positioning','Unavailable'),expiration=meta.get('expiration'),days_to_expiry=days))
    return rows,unavailable
