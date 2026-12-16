class Warmup:
    def __init__(self,required=200):
        if required<1: raise ValueError('Invalid warmup')
        self.required=required; self.count=0; self.identity=None
    def observe(self,identity,valid=True):
        if identity!=self.identity: self.identity=identity; self.count=0
        self.count=self.count+1 if valid else 0
        return self.count>=self.required
