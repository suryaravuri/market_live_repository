import argparse
import math
import pandas as pd
from .databento_provider import fetch
from .futures_store import save
from .futures_config import CONTINUOUS_SYMBOLS

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--start',required=True); p.add_argument('--end',required=True)
    p.add_argument('--max-cost',type=float,default=.10)
    a=p.parse_args()
    start,end=pd.Timestamp(a.start),pd.Timestamp(a.end)
    if start.tzinfo is None or end.tzinfo is None or start>=end: p.error('Use ordered timezone-aware timestamps')
    if not math.isfinite(a.max_cost) or a.max_cost<0: p.error('Invalid cost limit')
    df=fetch(a.start,a.end,a.max_cost)
    if df.empty: raise RuntimeError('No candles returned')
    print(df.groupby('symbol').size().to_string())
    print('Missing:', sorted(set(CONTINUOUS_SYMBOLS)-set(df.symbol)))
    print('Rows saved:',save(df))
if __name__=='__main__': main()
