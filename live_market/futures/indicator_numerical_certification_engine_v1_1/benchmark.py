"""Reproducible OFFLINE synthetic unit benchmarks, never historical data."""
import argparse,gzip,json,platform,time
from collections import Counter
from pathlib import Path
import pandas as pd
import numpy as np
from .audit import audit,compare_group,CONTEXTS,prepare,sequences,calculate,encode
from .export import Exporter,expand_event
from .reference import cached_bands
from .regression import regression
from ..indicator_numerical_certification_engine_v1 import audit as old
from ..indicator_numerical_certification_engine_v1.test_engine import bar_rows

def benchmark():
    rows=[dict(r,alias='MES.c.0') for r in bar_rows(360)]
    rows.pop(10)
    for r in rows[-30:]:r['instrument_id']=3
    start=time.perf_counter();r1=old.audit(rows,'MES.c.0',lambda x:None);v1_s=time.perf_counter()-start
    start=time.perf_counter();r2=audit(rows,'MES.c.0',lambda x:None);v11_s=time.perf_counter()-start
    reg=regression(r1,r2,strict_config=False)
    if not reg['passed']:raise AssertionError('matrix regression failed')
    d=sequences(prepare([dict(r,alias='MES.c.0') for r in bar_rows(250)],'MES.c.0'),'MES')['strict'][1]
    _,age,vals=calculate(d,'contract_retention',1)
    # Inject known legacy-only discrepancies for a reproducible export stress test.
    vals['pandas'].loc[30:129,'bb_upper']+=1e-6;vals['pandas'].loc[30:129,'bb_lower']-=1e-6
    c1=Counter();c2=Counter();mx1={};mx2={};full=[];bundles=[]
    start=time.perf_counter()
    for p,q in CONTEXTS:old.compare(d,vals,age,'MES.c.0',p,q,1,.25,full.append,c1,mx1,{},set())
    compare_v1_s=time.perf_counter()-start
    cached_bands.cache_clear()
    start=time.perf_counter();compare_group(d,vals,age,'MES.c.0',CONTEXTS,1,.25,bundles.append,c2,mx2,{},set());compare_v11_s=time.perf_counter()-start
    cache=cached_bands.cache_info()
    base=Counter(map(encode,full));expanded=Counter(encode(y) for x in bundles for y in expand_event(x))
    if not (base==expanded and c1==c2 and mx1==mx2):raise AssertionError('lossless comparison regression failed')
    # Original JSONL gzip (same logical records), V1.1 compact and summary.
    exports={}
    for mode in ('full','compact','summary'):
        lines=[];e=Exporter(lines.append,mode)
        t=time.perf_counter()
        for x in bundles:e(x)
        raw=''.join(lines).encode();compressed=gzip.compress(raw,compresslevel=6,mtime=0)
        exports[mode]=dict(logical_records=e.stats['logical_records'],physical_records=e.stats['physical_records'],gzip_bytes=len(compressed),plain_bytes=len(raw),encode_compress_seconds=round(time.perf_counter()-t,6),omitted_legacy_bb_records=e.stats['omitted_legacy_bb_logical_records'])
    return dict(status='OFFLINE_SYNTHETIC_BENCHMARK_ONLY',financial_backtest='BLOCKED',python=platform.python_version(),pandas=pd.__version__,numpy=np.__version__,matrix=dict(rows=len(rows),v1_seconds=v1_s,v1_1_seconds=v11_s,speedup=v1_s/v11_s,regression=reg,optimization=r2['optimization']),mismatch_stress=dict(logical_records=len(full),bundles=len(bundles),lossless_event_multiset=True,v1_seconds=compare_v1_s,v1_1_seconds=compare_v11_s,speedup=compare_v1_s/compare_v11_s,decimal_cache_hits=cache.hits,decimal_cache_misses=cache.misses,exports=exports))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=benchmark();a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8');print(json.dumps(result,indent=2))
