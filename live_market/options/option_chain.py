import math
from datetime import datetime, timezone

def number(v):
    try:
        x=float(v); return x if math.isfinite(x) else None
    except (TypeError,ValueError): return None

def normalize(c,s,spot):
    q=s.get('latestQuote') or {}; t=s.get('latestTrade') or {}; g=s.get('greeks') or {}
    bid,ask=number(q.get('bp')),number(q.get('ap'))
    mid=(bid+ask)/2 if bid is not None and ask is not None and 0<=bid<=ask and ask>0 else None
    strike=float(c['strike_price']); kind=c['type']; oi=number(c.get('open_interest'))
    intrinsic=max(spot-strike,0) if kind=='call' else max(strike-spot,0)
    return dict(contract=c['symbol'],expiration=c['expiration_date'],type=kind,strike=strike,bid=bid,ask=ask,mid=mid,spread_pct=(ask-bid)/mid*100 if mid else None,last=number(t.get('p')),quote_timestamp=q.get('t'),trade_timestamp=t.get('t'),iv=number(s.get('impliedVolatility')),open_interest=oi,open_interest_date=c.get('open_interest_date'),multiplier=number(c.get('size')),volume=None,intrinsic=intrinsic,extrinsic=mid-intrinsic if mid is not None else None,**{k:number(g.get(k)) for k in ('delta','gamma','theta','vega')})

def metrics(contracts):
    from datetime import date
    result = {}
    for expiry in sorted({c['expiration_date'] for c in contracts}):
        rows = [c for c in contracts if c['expiration_date']==expiry]
        def valid(c):
            n=number(c.get('open_interest'))
            return n is not None and n>=0
        known=[c for c in rows if valid(c)]
        coverage=len(known)/len(rows)
        dates={str(c.get('open_interest_date') or '') for c in known}
        try:
            consistent=len(dates)==1 and bool(date.fromisoformat(next(iter(dates))))
        except (ValueError, StopIteration): consistent=False
        sides={k:[c for c in rows if c['type']==k] for k in ('call','put')}
        cov={k:sum(valid(c) for c in v)/len(v) if v else 0 for k,v in sides.items()}
        complete=coverage==1 and consistent and all(sides.values())
        eligible=consistent and min(cov.values())>=.9
        calls=sum(number(c['open_interest']) for c in known if c['type']=='call')
        puts=sum(number(c['open_interest']) for c in known if c['type']=='put')
        ratio=puts/calls if calls else None
        pain=None
        if (complete or eligible) and calls>0 and puts>0 and all(number(c.get('size'))==100 for c in rows):
            strikes=sorted({float(c['strike_price']) for c in rows})
            pain=min(strikes,key=lambda p:sum(number(c['open_interest'])*100*max(p-float(c['strike_price']) if c['type']=='call' else float(c['strike_price'])-p,0) for c in known))
        result[expiry]=dict(contracts=len(rows),oi_available=len(known),oi_missing=len(rows)-len(known),oi_coverage_pct=round(coverage*100,2),call_coverage_pct=round(cov['call']*100,2),put_coverage_pct=round(cov['put']*100,2),oi_complete=complete,oi_date=next(iter(dates)) if consistent else None,oi_dates=sorted(dates),oi_date_consistent=consistent,call_oi=calls if complete else None,put_oi=puts if complete else None,pcr=ratio if complete else None,max_pain=pain if complete else None,partial_pcr=ratio if eligible and not complete else None,partial_max_pain=pain if eligible and not complete else None,broadcast_eligible=False,scope='all discovered active contracts; not independently verified exchange-wide')
    return result
