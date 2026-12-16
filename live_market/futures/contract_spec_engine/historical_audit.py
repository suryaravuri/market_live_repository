from collections import Counter
from ..historical_engine.reader import candles,dictionaries
from ..rollover_engine.rollover_detector import Detector,identity
from .contract_resolver import Resolver
from .tick_calculator import ticks

def audit(c,alias,s,start,end):
    states={};counts=Counter();det=Detector()
    for b in candles(c,alias,start,end):
        if det.observe(b):counts['rollovers']+=1
        i=identity(b)
        if i not in states:states[i]=Resolver(list(dictionaries(c.execute('SELECT * FROM futures.contract_definitions WHERE publisher_id=%s AND instrument_id=%s',i))))
        counts['bars']+=1;counts[states[i].at(s,b['ts'])]+=1
        try:
            for k in ('open','high','low','close'):ticks(s,b[k])
        except (ValueError,ArithmeticError):counts['off_grid_bars']+=1
    return dict(alias=alias,**counts,segments=counts['rollovers']+bool(counts['bars']),financial_backtest='BLOCKED')
