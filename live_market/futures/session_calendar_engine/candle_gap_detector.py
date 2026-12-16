from datetime import timedelta
from .session_resolver import resolve
class Gaps:
    def __init__(self):self.previous=None
    def observe(self,symbol,t,identity):
        old=self.previous;self.previous=(t,identity)
        if not old:return {}
        if t<=old[0]:raise ValueError('Unordered bars')
        counts={}; x=old[0]+timedelta(minutes=1)
        while x<t:
            status=resolve(symbol,x)[1] if old[1]==identity else 'ROLLOVER_BOUNDARY'
            counts[status]=counts.get(status,0)+1;x+=timedelta(minutes=1)
        return counts
