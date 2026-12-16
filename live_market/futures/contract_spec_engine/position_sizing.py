from .tick_calculator import ticks
from .spec_registry import dec

def size(s,budget,entry,stop,side,fees=0,slippage_ticks=0):
    distance=ticks(s,entry)-ticks(s,stop);f=dec(fees);sl=dec(slippage_ticks);b=dec(budget)
    if side not in ('LONG','SHORT') or distance*(1 if side=='LONG' else -1)<=0 or min(f,sl,b)<0 or sl!=sl.to_integral_value():raise ValueError('Invalid risk inputs')
    return int(b//((abs(distance)+sl)*dec(s['tick_value'])+f))
