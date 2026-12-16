def classify(missing,resets,tolerance):
    n=missing.get('PROVISIONAL_OPEN',0)
    candidate=0<n<=tolerance
    return dict(elapsed=sum(missing.values()),open_minutes=n,provisional_closed=missing.get('PROVISIONAL_CLOSED',0),unknown=missing.get('UNKNOWN_SCHEDULE',0),rollover=missing.get('ROLLOVER_BOUNDARY',0),candidate=candidate,effective_preservation=candidate and not resets,overridden=candidate and bool(resets))
