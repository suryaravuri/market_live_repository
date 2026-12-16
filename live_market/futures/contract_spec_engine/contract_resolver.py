from ..historical_engine.engine import stamp,available
from .spec_validator import validate
class Resolver:
    def __init__(self,rows):
        self.rows=iter(sorted(rows,key=available));self.pending=next(self.rows,None);self.current=[];self.clock=''
    def at(self,s,ts):
        t=stamp(ts)
        if t<self.clock: raise ValueError('Backward clock')
        self.clock=t
        while self.pending is not None and available(self.pending)<=t:
            r=self.pending;self.pending=next(self.rows,None)
            if not self.current or available(r)>available(self.current[0]): self.current=[]
            self.current.append(r)
        if not self.current:return 'UNAVAILABLE'
        try:
            for r in self.current:
                if r['security_update_action'] not in ('A','M','ADD','MODIFY') or not stamp(r['activation'])<=t<stamp(r['expiration']):raise ValueError('Lifecycle')
                validate(s,r)
            if len({(r['raw_symbol'],r['activation'],r['expiration']) for r in self.current})!=1:raise ValueError('Conflict')
        except (ValueError,TypeError,ArithmeticError,KeyError):return 'BLOCKED'
        return 'MATCH_HISTORICAL_UNCERTIFIED'
