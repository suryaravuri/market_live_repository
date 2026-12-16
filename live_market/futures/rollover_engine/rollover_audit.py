from collections import Counter
from .rollover_detector import Detector,identity
from .indicator_manager import Warmup
from .position_manager import PositionManager
from .rollover_policy import eligible
from .price_adjustment import gap,ResearchAdjustment
from .contract_lifecycle import resolver
from ..historical_engine.quality import quality

def audit(conn,alias,start,end,warmup):
    from ..historical_engine.reader import candles
    d=Detector(); w=Warmup(warmup); p=PositionManager(); adjustment=ResearchAdjustment(); defs={}; counts=Counter(); events=[]; segments=0
    for b in candles(conn,alias,start,end):
        first=d.previous is None; e=d.observe(b); i=identity(b)
        if first or e: segments+=1
        if e:
            e['gap']=str(gap(e)); adjustment.roll(e); e['research_offset']=str(adjustment.offset)
            # Hypothetical old-contract position, not an actual trade.
            probe=PositionManager(); probe.open(e['old_identity']); e['position_probe']=probe.observe(i); events.append(e)
        if i not in defs: defs[i]=resolver(conn,i)
        status=defs[i].at(alias,b['ts'])['status']; valid=status=='CANDIDATE' and not quality(b['ts'])['known_degraded']
        ready=w.observe(i,valid); counts['bars']+=1; counts['definition_'+status]+=1
        counts['research_eligible' if eligible(ready,valid,p.unresolved) else 'research_blocked']+=1
    return dict(alias=alias,counts=dict(counts),segments=segments,rollovers=events,financial_backtest='BLOCKED')
