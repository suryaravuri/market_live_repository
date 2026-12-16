from datetime import timedelta, timezone, datetime
from functools import lru_cache
from ..session_calendar_engine.session_resolver import resolve, intervals
from ..session_calendar_engine.timezone_manager import utc, CT
from ..session_calendar_engine.calendar_registry import load

def trading_date(symbol, ts):
    return resolve(symbol, utc(ts))[0]

@lru_cache(maxsize=16384)
def reporting_age(symbol, ref_day, day):
    if ref_day > day: return None
    age=0
    while ref_day < day:
        ref_day += timedelta(days=1)
        spans=intervals(symbol,ref_day)
        if spans is None: return None
        if spans: age+=1
    return age

def freshness(symbol, observation, cutoff, max_sessions):
    if observation['status'] not in ('AVAILABLE','STALE'): return observation['status']
    ref=datetime.fromisoformat(observation['reference'][:19]).replace(tzinfo=timezone.utc)
    now=utc(cutoff)
    if ref>now: return 'INVALID_HISTORY'
    # Reference timestamp convention is not certified. Use the same exchange-date
    # mapping on both ends; never claim a verified publication deadline.
    a,b=trading_date(symbol,ref),trading_date(symbol,now)
    if intervals(symbol,a) is None or intervals(symbol,b) is None: return 'UNKNOWN_REPORTING_SCHEDULE'
    age=reporting_age(symbol,a,b)
    if age is None:return 'UNKNOWN_REPORTING_SCHEDULE'
    return 'PROVISIONAL_STALE' if age>max_sessions else 'PROVISIONAL_FRESH'

def evidence():
    return {'calendar':load(),'historical_verified':False,'publication_deadlines_verified':False,'reference_date_convention_verified':False,'source':'https://www.cmegroup.com/trading-hours','verification':'Inherited V1 evidence only; no new historical certification'}
