from .spec_registry import dec

def ticks(s,price):
    n=dec(price)/dec(s['tick'])
    if n!=n.to_integral_value():raise ValueError('Off tick grid')
    return n
