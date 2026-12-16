from collections import Counter
from ..historical_engine.reader import candles,metadata
from ..historical_engine.engine import Timeline,end_bar
from ..historical_engine.quality import quality
from ..rollover_engine.rollover_detector import Detector,identity
from ..contract_spec_engine.contract_resolver import Resolver
from ..session_calendar_engine.candle_gap_detector import Gaps
from ..session_calendar_engine.timezone_manager import utc
from ..session_calendar_engine_v2.schedule import resolve,freshness
from ..session_calendar_engine_v2.policy import Policy
from .indicators import Indicators
from .gap_evidence import classify
from .evidence import gates

def audit(conn,alias,spec,start,end,baseline,emit):
    policies={n:Policy(200,n) for n in (0,1,3,5)}; indicators={n:Indicators() for n in policies}; counts=Counter(); extra={n:Counter() for n in policies};states={};det=Detector();gaps=Gaps();root=alias.split('.')[0];prev=None
    for b in candles(conn,alias,start,end):
        t=utc(b['ts']);i=identity(b);roll=det.observe(b);counts['bars']+=1;counts['rollovers']+=bool(roll)
        if i not in states:
            defs,stats=metadata(conn,*i);states[i]=(Resolver(defs),Timeline(stats))
        resolver,timeline=states[i];status=resolver.at(spec,b['ts']);cutoff=end_bar(b['ts']);timeline.advance(cutoff)
        stats=[freshness(root,timeline.latest(k,72),cutoff,1) for k in ('OPEN_INTEREST','SETTLEMENT_PRICE')]
        day,session=resolve(root,t);missing=gaps.observe(root,t,i);degraded=quality(b['ts'])['known_degraded'];counts['spec_'+status]+=1
        for k,v in zip(('OI','SETTLEMENT'),stats):counts[k+'_'+v]+=1
        details={}
        for n,p in policies.items():
            reasons,resets=p.observe(i,session,status,degraded,missing,stats,True,False)
            d=classify(missing,resets,n);extra[n].update({k:int(d[k]) for k in ('candidate','effective_preservation','overridden')})
            if resets:indicators[n]=Indicators()
            if 'INVALID_BAR' not in resets:
                try:
                    v=indicators[n].update(float(b['high']),float(b['low']),float(b['close']))
                    extra[n]['indicator_updates']+=1
                    if all(x is not None for x in (v['ema'][200],v['rsi'],v['atr'],v['signal'])):extra[n]['indicator_ready']+=1
                except (ValueError,TypeError,OverflowError):extra[n]['indicator_errors']+=1;indicators[n]=Indicators()
            details[str(n)]={**d,'resets':resets,'reasons':reasons}
        if session=='PROVISIONAL_CLOSED' or any(d['overridden'] for d in details.values()):emit(dict(alias=alias,ts=t.isoformat(),previous_ts=prev,identity=list(i),trading_date=str(day),session=session,ohlcv={k:b[k] for k in ('open','high','low','close','volume')},policies=details))
        prev=t.isoformat()
    comparisons={}
    for n,p in policies.items():
        ref=baseline[str(n or 3)][alias];expected=ref['policies']['strict' if n==0 else 'diagnostic'];actual=dict(p.counts)
        comparisons[str(n)]=dict(actual=actual,diagnostics=dict(extra[n]),match=actual==expected and counts['bars']==ref['bars'] and counts['rollovers']==ref['rollovers'])
    g=gates(all(x['match'] for x in comparisons.values()),all(extra[n]['indicator_updates'] and not extra[n]['indicator_errors'] for n in policies))
    return dict(alias=alias,counts=dict(counts),policies=comparisons,gates=g,financial_backtest='BLOCKED')
