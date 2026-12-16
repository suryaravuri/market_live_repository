from datetime import timedelta,datetime,time
from functools import lru_cache
from .timezone_manager import CT,utc
from .calendar_registry import load
from .holiday_manager import holiday
@lru_cache(maxsize=8192)
def intervals(symbol,day):
    s=load()[0]['products'][symbol]
    override=load()[1]['overrides'].get(symbol,{}).get(day.isoformat())
    if override is not None:
        if not override.get('verified') or not override.get('source'): return None
        return tuple((utc(a),utc(b)) for a,b in override['intervals_utc'])
    if holiday(day) or holiday(day-timedelta(days=1)) or not ('2025-12-01'<=day.isoformat()<='2026-12-04'):return None
    if day.weekday()>=5:return ()
    a=datetime.combine(day-timedelta(days=1),time.fromisoformat(s['open_ct']),CT)
    b=datetime.combine(day,time.fromisoformat(s['close_ct']),CT)
    return ((utc(a),utc(b)),)
def resolve(symbol,ts):
    t=utc(ts); local=t.astimezone(CT); day=local.date()+timedelta(days=local.hour>=17)
    spans=intervals(symbol,day)
    if spans is None:return day,'UNKNOWN_SCHEDULE'
    return day,'PROVISIONAL_OPEN' if any(a<=t<b for a,b in spans) else 'PROVISIONAL_CLOSED'
