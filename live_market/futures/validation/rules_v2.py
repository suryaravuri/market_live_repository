"""Pure, conservative validation rules; no provider requests."""
import re
from datetime import datetime
from decimal import Decimal
SPECS = dict(zip('ES MES NQ MNQ YM MYM RTY M2K GC MGC SI SIL CL MCL NG MNG'.split(),[(e,u,Decimal(q),Decimal(t)) for e,u,q,t in [
('XCME','IPNT','50','.25'),('XCME','IPNT','5','.25'),('XCME','IPNT','20','.25'),('XCME','IPNT','2','.25'),('XCBT','IPNT','5','1'),('XCBT','IPNT','.5','1'),('XCME','IPNT','50','.1'),('XCME','IPNT','5','.1'),('XCEC','TRYOZ','100','.1'),('XCEC','TRYOZ','10','.1'),('XCEC','TRYOZ','5000','.005'),('XCEC','TRYOZ','1000','.005'),('XNYM','BBL','1000','.01'),('XNYM','BBL','100','.01'),('XNYM','MMBTU','10000','.001'),('XNYM','MMBTU','1000','.001')]]))
def stamp(s):
    m=re.fullmatch(r'(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(?:Z|\+00:00)',str(s))
    if not m: raise ValueError('Noncanonical UTC timestamp')
    datetime.fromisoformat(m[1]+'T'+m[2]); return m[1]+' '+m[2]+'.'+(m[3] or '').ljust(9,'0')
def spec(alias,asset,exchange,currency,unit,qty,tick,mult):
    if alias.split('.')[0]!=asset or asset not in SPECS: raise ValueError('Unknown product')
    e,u,q,t=SPECS[asset]
    if (exchange,currency,unit)!=(e,'USD',u) or Decimal(str(qty))!=q or Decimal(str(tick))!=t: raise ValueError('Specification mismatch')
    if mult is not None and Decimal(str(mult))!=q: raise ValueError('Multiplier conflict')
    return {'multiplier':str(q),'tick_value':str(q*t),'source':'contract_multiplier' if mult is not None else 'unit_of_measure_qty','reference':'user diagnostics; exchange verification pending'}
def enum_map(cls,values):
    result={}
    for v in values:
        try: result[v]=cls(v).name
        except (ValueError,TypeError,AttributeError): result[v]='UNKNOWN'
    return result
