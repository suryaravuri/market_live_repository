import math

def open_trade(signal, bar, tick, multiplier, slip):
    direction=1 if signal['signal'].endswith('BUY') else -1
    entry=(math.ceil(bar.open/tick-1e-8) if direction==1 else math.floor(bar.open/tick+1e-8))*tick+direction*slip*tick
    risk=abs(signal['entry']-signal['stop'])
    return dict(direction=direction,entry=entry,stop=entry-direction*risk,target=entry+direction*2*risk,risk=risk,multiplier=multiplier,tick=tick,entry_time=bar.ts.isoformat(),signal_time=signal['signal_time'])

def exit_price(p,b):
    if p['direction']==1:
        if b.low<=p['stop']: return min(b.open,p['stop']),'STOP'
        if b.high>=p['target']: return p['target'],'TARGET'
    else:
        if b.high>=p['stop']: return max(b.open,p['stop']),'STOP'
        if b.low<=p['target']: return p['target'],'TARGET'
    return None

def close_trade(p,price,reason,ts,slip,commission):
    exit=price-p['direction']*slip*p['tick']; gross=(exit-p['entry'])*p['direction']*p['multiplier']
    return dict(**p,exit=exit,exit_time=ts.isoformat(),reason=reason,gross_pnl=gross,net_pnl=gross-2*commission)
