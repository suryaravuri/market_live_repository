"""Observed-bar indicators; no synthetic bars. Wilder RSI/ATR, SMA seeded EMA."""
class Average:
    def __init__(self,n,alpha): self.n=n; self.alpha=alpha; self.count=0; self.total=0.; self.value=None
    def update(self,x):
        self.count+=1
        if self.count<=self.n:
            self.total+=x
            if self.count==self.n:self.value=self.total/self.n
        else:self.value+=self.alpha*(x-self.value)
        return self.value
class Indicators:
    def __init__(self):
        self.ema={n:Average(n,2/(n+1)) for n in (9,12,20,26,50,200)}
        self.gain=Average(14,1/14);self.loss=Average(14,1/14);self.atr=Average(14,1/14);self.signal=Average(9,.2);self.prev=None
    def update(self,h,l,c):
        import math
        if not all(map(math.isfinite,(h,l,c))) or not l<=c<=h:raise ValueError('Invalid OHLC')
        e={n:a.update(c) for n,a in self.ema.items()};p=self.prev;self.prev=c
        atr=self.atr.update(h-l if p is None else max(h-l,abs(h-p),abs(l-p)))
        rsi=None
        if p is not None:
            g=self.gain.update(max(c-p,0));d=self.loss.update(max(p-c,0))
            if g is not None:rsi=50. if g==d==0 else 100. if d==0 else 100-100/(1+g/d)
        macd=None if e[12] is None or e[26] is None else e[12]-e[26]
        sig=None if macd is None else self.signal.update(macd)
        return dict(ema=e,rsi=rsi,atr=atr,macd=macd,signal=sig,histogram=None if sig is None else macd-sig)
