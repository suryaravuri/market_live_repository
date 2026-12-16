from datetime import timedelta
from functools import lru_cache
from .timezone_manager import utc,CT
from .holiday_manager import holiday
@lru_cache(maxsize=4096)
def session_age(ref,day):
    n=0;unknown=False
    while ref<day:
        ref+=timedelta(days=1)
        if holiday(ref):unknown=True
        elif ref.weekday()<5:n+=1
    return n,unknown

def classify(observation,cutoff,max_sessions=1):
    if observation['status'] not in ('AVAILABLE','STALE'):return observation['status']
    ref=utc(observation['reference'].replace(' ','T')+'+00:00'); now=utc(cutoff)
    if ref>now:return 'INVALID_HISTORY'
    age,unknown=session_age(ref.date(),now.astimezone(CT).date())
    if unknown:return 'UNKNOWN_REPORTING_SCHEDULE'
    return 'PROVISIONAL_STALE' if age>max_sessions else 'PROVISIONAL_FRESH'
