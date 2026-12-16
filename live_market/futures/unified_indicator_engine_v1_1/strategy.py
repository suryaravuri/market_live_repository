import types
import pandas as pd
from ..futures_trade_signals import evaluate_all,evaluate,completed
from ..unified_indicator_engine.engine import PROFILES
from .engine import Engine

def compare(raw,cutoff):
    # Execute original strategy rules with only completed-frame indicator provider substituted.
    frames={m:completed(raw,m,cutoff) for m in (1,5,15,60)}
    results=[]
    for profile in PROFILES:
        modified={}
        for m,d in frames.items():
            d=d.copy();e=Engine(profile); vals=[]
            for r in d.to_dict('records'):
                vals.append(e.update(r,session=str(pd.Timestamp(r['ts']).tz_convert('America/Chicago')-pd.Timedelta(hours=17))[:10]))
            if vals:
                for k in vals[0]:d[k]=[v[k] for v in vals]
            # Retain original minute-derived session_vwap, not aggregated proxy.
            modified[m]=d
        f=types.FunctionType(evaluate.__code__,{**evaluate.__globals__,'completed':lambda raw,m,cutoff:modified[m]},evaluate.__name__,evaluate.__defaults__)
        results.append([f(raw,cutoff,strategy=s) for s in ('breakout','pullback20','pullback50')])
    return results
