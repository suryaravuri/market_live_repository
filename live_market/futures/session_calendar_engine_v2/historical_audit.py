from collections import Counter
from ..historical_engine.reader import candles,metadata
from ..historical_engine.engine import Timeline,end_bar
from ..historical_engine.quality import quality
from ..rollover_engine.rollover_detector import Detector,identity
from ..contract_spec_engine.contract_resolver import Resolver
from ..session_calendar_engine.candle_gap_detector import Gaps
from ..session_calendar_engine.timezone_manager import utc
from .schedule import resolve,freshness
from .policy import Policy

def audit(conn,alias,spec,start,end,args,emit):
    counts=Counter(); states={};det=Detector();gaps=Gaps();symbol=alias.split('.')[0];previous=None
    policies={'strict':Policy(args.warmup,0),'diagnostic':Policy(args.warmup,args.short_gap_minutes)}
    for b in candles(conn,alias,start,end):
        t=utc(b['ts']);i=identity(b)
        if t.second or t.microsecond:raise ValueError('Non-minute bar')
        roll=det.observe(b)
        if roll:counts['rollovers']+=1
        if i not in states:
            defs,stats=metadata(conn,*i);states[i]=(Resolver(defs),Timeline(stats))
        resolver,timeline=states[i];status=resolver.at(spec,b['ts']);cutoff=end_bar(b['ts']);timeline.advance(cutoff)
        stats=[freshness(symbol,timeline.latest(k,72),cutoff,args.max_sessions) for k in ('OPEN_INTEREST','SETTLEMENT_PRICE')]
        day,session=resolve(symbol,t);missing=gaps.observe(symbol,t,i);degraded=quality(b['ts'])['known_degraded']
        counts['bars']+=1;counts[session]+=1;counts['spec_'+status]+=1
        for k,v in zip(('OI','SETTLEMENT'),stats):counts[k+'_'+v]+=1
        for k,v in missing.items():counts['gap_minutes_'+k]+=v
        n=sum(missing.values())
        if n:
            bucket=next((str(x) for x in (1,3,5,15,60,1440) if n<=x),'over_1440');counts['gap_events_le_'+bucket if bucket!='over_1440' else 'gap_events_over_1440']+=1
        details={}
        for name,policy in policies.items():
            reasons,resets=policy.observe(i,session,status,degraded,missing,stats,args.allow_provisional,args.require_stats)
            details[name]={'reasons':reasons,'resets':resets}
        if n or roll or session=='PROVISIONAL_CLOSED' or status!='MATCH_HISTORICAL_UNCERTIFIED' or any(x['resets'] and x['resets']!=['INVALID_BAR'] for x in details.values()):
            emit(dict(alias=alias,ts=t.isoformat(),previous_ts=previous,identity=list(i),trading_date=str(day),session=session,gap_minutes=n,gap_classes=missing,rollover=bool(roll),policies=details))
        previous=t.isoformat()
    return dict(alias=alias,**counts,policies={k:dict(v.counts) for k,v in policies.items()},financial_backtest='BLOCKED')
