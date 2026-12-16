import math

def payoff(kind, strike, premium, multiplier, quantity, prices):
    if kind not in ('call','put') or not all(math.isfinite(x) for x in (strike,premium,multiplier,quantity)) or strike<=0 or premium<0 or multiplier<=0 or quantity<=0:
        raise ValueError('Invalid contract inputs')
    scale=multiplier*quantity
    return {'max_loss':premium*scale,'max_profit':None if kind=='call' else (strike-premium)*scale,'breakeven':strike+premium if kind=='call' else strike-premium,'pnl':[(max(s-strike,0) if kind=='call' else max(strike-s,0))*scale-premium*scale for s in prices]}
