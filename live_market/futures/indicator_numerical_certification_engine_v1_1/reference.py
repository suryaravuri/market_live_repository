"""Reuse V1 numerical contract; cache ONLY exact ordered binary close windows."""
from functools import lru_cache
from decimal import Decimal, localcontext
from ..indicator_numerical_certification_engine_v1.reference import (
    FIELDS,BB,PRICE,batch,stable_bands,independent_vwap,decimal_bands)

@lru_cache(maxsize=32768)
def cached_bands(key):
    # hex encodes exact IEEE value, including signed zero; no decimal rounding or sorting.
    return decimal_bands(tuple(float.fromhex(x) for x in key))

def adjudicate(window,field,values):
    w=tuple(map(float,window))
    ref=cached_bands(tuple(x.hex() for x in w))[BB.index(field)]
    with localcontext() as ctx:
        ctx.prec=80
        errors={k:str(abs(Decimal.from_float(float(v))-ref)) if v is not None else None for k,v in values.items()}
        verdict={k:None if e is None else Decimal(e)<=Decimal('0.00000001') for k,e in errors.items()}
    return dict(window=list(w),decimal_reference=str(ref),decimal_absolute_errors=errors,decimal_within_tolerance=verdict)
