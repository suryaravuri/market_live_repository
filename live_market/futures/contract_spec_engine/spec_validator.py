import re
from .spec_registry import dec

def validate(s,r):
    if r['instrument_class']!='F' or r['security_type']!='FUT' or not re.fullmatch(re.escape(s['symbol'])+r'[FGHJKMNQUVXZ]\d{1,4}',str(r['raw_symbol'])): raise ValueError('Not recognized outright')
    for a,b in [('asset','symbol'),('exchange','exchange'),('currency','currency'),('unit_of_measure','unit')]:
        if r[a]!=s[b]: raise ValueError(a+' mismatch')
    if dec(r['unit_of_measure_qty'])!=dec(s['multiplier']) or dec(r['min_price_increment'])!=dec(s['tick']): raise ValueError('Size/tick mismatch')
    if r['contract_multiplier'] is not None and dec(r['contract_multiplier'])!=dec(s['multiplier']): raise ValueError('Multiplier mismatch')
