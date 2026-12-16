from ..unified_indicator_engine.engine import Engine as V1, PROFILES
from .precision import stable
class Engine(V1):
    def update(self,b,**kwargs):
        r=super().update(b,**kwargs)
        if r and len(self.window)==20:
            r['bb_middle'],r['bb_upper'],r['bb_lower']=stable(x[2] for x in self.window)
        return r
    def checkpoint(self):
        r=super().checkpoint();r['version']=11;return r
    @classmethod
    def restore(cls,r):
        if r['version']!=11:raise ValueError('version')
        return super().restore({**r,'version':1})
