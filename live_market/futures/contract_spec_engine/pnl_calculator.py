from .tick_calculator import ticks
from .spec_registry import dec

def pnl(s,entry,exit,side,quantity,entry_identity,exit_identity,fees=0,slippage_ticks=0):
    """Hypothetical arithmetic only; not an execution or certification."""
    if entry_identity is None or entry_identity!=exit_identity:raise ValueError('Cross-contract P&L forbidden')
    if side not in ('LONG','SHORT') or type(quantity) is not int or quantity<=0:raise ValueError('Invalid position')
    f=dec(fees);sl=dec(slippage_ticks)
    if f<0 or sl<0 or sl!=sl.to_integral_value():raise ValueError('Invalid costs')
    return ((ticks(s,exit)-ticks(s,entry))*(1 if side=='LONG' else -1)-sl)*dec(s['tick_value'])*quantity-f*quantity
