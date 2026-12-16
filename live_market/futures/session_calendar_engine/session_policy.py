def eligible(session,spec,warm,quality,stats,allow_provisional=False,require_stats=False):
    return bool(allow_provisional and session=='PROVISIONAL_OPEN' and spec=='MATCH_HISTORICAL_UNCERTIFIED' and warm and not quality and (not require_stats or all(s=='PROVISIONAL_FRESH' for s in stats)))
