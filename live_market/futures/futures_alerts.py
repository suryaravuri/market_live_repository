import pandas as pd

def expiry_alert(expiration,as_of):
    e=pd.to_datetime(expiration,utc=True,errors='coerce')
    if pd.isna(e): return None,None
    days=(e.date()-as_of.date()).days
    return days, 'EXPIRED' if e<=as_of else 'EXPIRY_WITHIN_14_DAYS' if days<=14 else None

def collect_alerts(rows,as_of):
    result=[]
    for r in rows:
        for flag in r['signals']:
            if flag in ('ABOVE_APPROX_VWAP','BELOW_APPROX_VWAP'):
                continue
            expiry=flag in ('EXPIRED','EXPIRY_WITHIN_14_DAYS')
            result.append(dict(symbol=r['symbol'],contract=r['contract'],code=flag,
                timestamp=as_of.isoformat() if expiry else r['candle_timestamp'],
                basis='generation_date' if expiry else 'historical_1m',
                days_to_expiry=r['days_to_expiry'] if expiry else None,
                relative_volume=r['relative_volume'] if flag=='HIGH_RELATIVE_VOLUME' else None))
    return result
