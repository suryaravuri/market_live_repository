from collections import Counter
from ..rollover_engine.indicator_manager import Warmup

class Policy:
    def __init__(self, warmup, tolerance=0):
        self.warm=Warmup(warmup);self.tolerance=tolerance;self.counts=Counter()
    def observe(self, identity, session, spec, degraded, missing, stats, allow, require):
        reasons=[]; reset=[]
        if self.warm.identity!=identity:reset.append('INITIAL' if self.warm.identity is None else 'ROLLOVER')
        if missing.get('UNKNOWN_SCHEDULE'):reset.append('UNKNOWN_GAP')
        n=missing.get('PROVISIONAL_OPEN',0)
        if n>self.tolerance:reset.append('OPEN_GAP')
        elif n:self.counts['tolerated_gap_events']+=1;reasons.append('SHORT_GAP_OBSERVATION')
        if session!='PROVISIONAL_OPEN':reasons.append('SESSION')
        if spec!='MATCH_HISTORICAL_UNCERTIFIED':reasons.append('SPEC')
        if degraded:reasons.append('DEGRADED')
        valid=not any(x in reasons for x in ('SESSION','SPEC','DEGRADED'))
        if not valid:reset.append('INVALID_BAR')
        if reset:
            self.counts['reset_events']+=1
            for r in reset:self.counts['reset_'+r]+=1
            self.warm.count=0
        ready=self.warm.observe(identity,valid)
        if not ready:reasons.append('WARMUP')
        if not allow:reasons.append('PROVISIONAL_DISABLED')
        if require and any(s!='PROVISIONAL_FRESH' for s in stats):reasons.append('STATS')
        self.counts['bars']+=1
        self.counts['blocked' if reasons else 'eligible']+=1
        if reasons:
            self.counts['primary_'+reasons[0]]+=1
            for r in reasons:self.counts['reason_'+r]+=1
        return reasons,reset
