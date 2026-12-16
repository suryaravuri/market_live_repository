def calculate(entry,exit,quantity,side,tick,size):
    if quantity<1 or tick<=0 or size<=0 or side not in ('Long','Short'): raise ValueError('Invalid inputs')
    move=(exit-entry)*(1 if side=='Long' else -1)
    return {'gross_pnl':move*size*quantity,'tick_value':tick*size,'notional':abs(entry*size*quantity),'ticks':move/tick}
