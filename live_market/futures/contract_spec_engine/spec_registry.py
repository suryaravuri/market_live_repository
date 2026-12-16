import json
from pathlib import Path
from decimal import Decimal

def dec(x):
    d=Decimal(str(x))
    if not d.is_finite(): raise ValueError('Nonfinite decimal')
    return d

def load():
    data=json.loads(Path(__file__).with_name('exchange_specs.json').read_text())
    for s in data.values():
        if dec(s['tick'])<=0 or dec(s['multiplier'])<=0 or dec(s['tick'])*dec(s['multiplier'])!=dec(s['tick_value']): raise ValueError('Invalid registry')
    return data
