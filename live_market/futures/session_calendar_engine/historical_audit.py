from collections import Counter
from ..historical_engine.reader import candles,metadata
from ..historical_engine.engine import Timeline,end_bar
from ..historical_engine.quality import quality
from ..rollover_engine.rollover_detector import Detector,identity
from ..rollover_engine.indicator_manager import Warmup
from ..contract_spec_engine.contract_resolver import Resolver
from .timezone_manager import utc
from .session_resolver import resolve
from .candle_gap_detector import Gaps
from .freshness_engine import classify
from .session_policy import eligible

def audit(conn,alias,spec,start,end,args):
    counts=Counter(); states={}; det=Detector(); warm=Warmup(args.warmup); gaps=Gaps(); symbol=alias.split('.')[0]
    for b in candles(conn,alias,start,end):
        t=utc(b['ts']); i=identity(b)
        if t.second or t.microsecond:raise ValueError('Non-minute bar')
        if det.observe(b):counts['rollovers']+=1
        if i not in states:
            defs,stats=metadata(conn,*i);states[i]=(Resolver(defs),Timeline(stats))
        resolver,timeline=states[i]; status=resolver.at(spec,b['ts']); cutoff=end_bar(b['ts']);timeline.advance(cutoff)
        stats=[classify(timeline.latest(k,72),cutoff,args.max_sessions) for k in ('OPEN_INTEREST','SETTLEMENT_PRICE')]
        day,session=resolve(symbol,t); missing=gaps.observe(symbol,t,i)
        for k,v in missing.items():counts['gap_minutes_'+k]+=v
        degraded=quality(b['ts'])['known_degraded']; valid=session=='PROVISIONAL_OPEN' and status=='MATCH_HISTORICAL_UNCERTIFIED' and not degraded
        if missing.get('PROVISIONAL_OPEN') or missing.get('UNKNOWN_SCHEDULE'):warm.count=0
        ready=warm.observe(i,valid); counts['bars']+=1;counts[session]+=1;counts['spec_'+status]+=1
        for k,v in zip(('OI','SETTLEMENT'),stats):counts[k+'_'+v]+=1
        counts['research_eligible' if eligible(session,status,ready,degraded,stats,args.allow_provisional,args.require_stats) else 'research_blocked']+=1
    return dict(alias=alias,**counts,financial_backtest='BLOCKED')
