from ..historical_engine.engine import stamp,end_bar

def identity(b): return (b['publisher_id'],b['instrument_id'])
class Detector:
    def __init__(self): self.previous=None
    def observe(self,b):
        old=self.previous
        if old and (old['alias']!=b['alias'] or stamp(old['ts'])>=stamp(b['ts'])): raise ValueError('Mixed alias or unordered/overlapping bars')
        self.previous=b
        if old and identity(old)!=identity(b):
            return dict(alias=b['alias'],observed_at=end_bar(b['ts']),old_identity=identity(old),new_identity=identity(b),old_bar=old['ts'],new_bar=b['ts'],old_close=old['close'],new_open=b['open'])
