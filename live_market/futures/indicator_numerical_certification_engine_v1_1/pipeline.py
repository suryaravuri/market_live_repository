"""Frozen dataset numerical certification diagnostics. PostgreSQL reads only."""
import argparse
import csv
import gzip
import io
import os
import sys
import time
import zipfile
from collections import Counter
from .export import Exporter,MODES
from .regression import baseline,regression
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import pandas as pd
from . import VERSION,TOLERANCE
from .audit import audit, fixture_audit, fixtures, BLOCKED, encode
from ..trade_event_aggregation_engine_v2.pipeline import fetch, source, digest, atomic, read, verify, index, fingerprint
from ..historical_evidence_certification_engine_v2.registry import load as evidence_load

ALIASES=('ES.c.0','MES.c.0','NQ.c.0','MNQ.c.0','YM.c.0','MYM.c.0','RTY.c.0','M2K.c.0',
         'GC.n.0','MGC.v.0','SI.n.0','SIL.n.0','CL.c.0','MCL.c.0','NG.c.0','MNG.c.0')
PILOT=('ES.c.0','GC.n.0','CL.c.0','NG.c.0','MNG.c.0')

def export_csv(folder,done):
    p=folder/'metrics.csv';tmp=p.with_suffix('.tmp')
    with tmp.open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['alias','metric','count','max_absolute_error','max_error_ts','left','right','max_error_ticks'])
        for alias,r in sorted(done.items()):
            for k,n in sorted(r['counts'].items()):w.writerow([alias,k,n,'','','','',''])
            for k,x in sorted(r['maximum_errors'].items()):
                w.writerow([alias,k,'',x['absolute_error'],x['ts'],x['left'],x['right'],x['ticks']])
    os.replace(tmp,p)

def expected_inputs(summary,dataset_id,aliases):
    s=read(summary)
    if s['config']['dataset_id']!=dataset_id:raise ValueError('dataset id mismatch')
    out={}
    for alias in aliases:
        r=s['instruments'][alias]['comparison']
        h=r['right_sha256']
        if not r['equal'] or r['left_sha256']!=h or r['left_rows']!=r['right_rows'] or r['right_rows']<=0 or len(h)!=64:
            raise ValueError('reconciliation not equal '+alias)
        out[alias]={'sha256':h,'rows':r['right_rows']}
    return out

def verify_v11(folder,alias,config):
    p=folder/(alias+'.json');q=folder/(alias+'.checkpoint.json');a=folder/(alias+'.jsonl.gz');v=folder/(alias+'.review.jsonl')
    if not q.exists():return None
    cp=read(q)
    if cp!={'report':digest(p),'events':digest(a),'review':digest(v)}:raise ValueError('checkpoint hash mismatch '+alias)
    r=read(p)
    if r['config']!=config or r['alias']!=alias:raise ValueError('checkpoint config mismatch')
    return r

def review_zip(folder,done):
    """Bounded review bundle, never includes full anomaly streams."""
    dst=folder/'review.zip';tmp=folder/'review.zip.tmp'
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        names=['manifest.json','summary.json','metrics.csv']
        for alias in sorted(done):names += [alias+'.json',alias+'.checkpoint.json',alias+'.review.jsonl']
        for name in names:z.write(folder/name,name)
        z.writestr('REVIEW_ONLY.txt','Review bundle omits full anomaly gzip streams. Retain local run directory and checkpoints. Review event samples may be capped; all numerical aggregate counts and maxima remain in JSON/CSV. Financial backtesting BLOCKED.\n')
    os.replace(tmp,dst)

def worker(folder,alias,config,resume):
    folder=Path(folder);start=time.perf_counter();rows=fetch(alias)
    h=fingerprint(index(rows));expected=config['expected'][alias]
    if h!=expected['sha256'] or len(rows)!=expected['rows']:raise ValueError('frozen dataset mismatch '+alias)
    if resume:
        r=verify_v11(folder,alias,config)
        if r is not None:return r,True
    print(f'{alias}: {len(rows):,} frozen candles verified; auditing all 64 combinations',flush=True)
    p=folder/(alias+'.json');a=folder/(alias+'.jsonl.gz');t=a.with_suffix('.tmp')
    review=folder/(alias+'.review.jsonl');rt=review.with_suffix('.tmp')
    review_counts=Counter();review_limit=config['review_samples']
    with t.open('wb') as stream,gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0,compresslevel=config['gzip_level']) as gz,io.TextIOWrapper(gz,encoding='utf8') as f,rt.open('w',encoding='utf8') as rv:
        exporter=Exporter(f.write,config['export'])
        def emit(event):
            exporter(event)
            kind=event['kind']
            # ES archived/replayed/missing evidence is mandatory in the review ZIP.
            if kind.startswith('es_') or (kind!='numerical_bundle' and review_counts[kind]<review_limit) or (kind=='numerical_bundle' and review_counts[kind]<min(20,review_limit)):
                rv.write(encode(event)+'\n');review_counts[kind]+=1
        r=audit(rows,alias,emit,config['step'],progress=lambda message:print(message,flush=True))
    os.replace(t,a);os.replace(rt,review)
    r.update(alias=alias,config=config,input_sha256=h,elapsed_seconds=round(time.perf_counter()-start,3),
             export_stats=dict(exporter.stats),event_bytes=a.stat().st_size,review_samples=dict(review_counts))
    if alias=='ES.c.0':
        ref,provenance=baseline();r['v1_regression']=regression(ref,r);r['v1_regression']['provenance']=provenance
    atomic(p,r);atomic(folder/(alias+'.checkpoint.json'),{'report':digest(p),'events':digest(a),'review':digest(review)})
    return r,False

def offline(folder):
    folder.mkdir(parents=True,exist_ok=True);events=[]
    result=fixture_audit(events.append)
    # Offline fixture comparison never masquerades as a historical DB replay.
    p=folder/'es_saved_cases.json';atomic(p,dict(result,events=events,**BLOCKED,status='OFFLINE_FIXTURE_ONLY'))
    with (folder/'es_saved_cases.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['policy','minutes','ts','field','saved_pandas','saved_stream','stable','decimal_reference','saved_pandas_decimal_error','saved_stream_decimal_error','stable_decimal_error'])
        for r in events:
            e=r['decimal_absolute_errors']
            w.writerow([r['policy'],r['minutes'],r['ts'],r['field'],r['expected_pandas'],r['actual_engine'],r['stable_batch'],r['decimal_reference'],e['saved_pandas'],e['saved_stream'],e['stable_batch']])
    print(result['counts'],flush=True);print('OFFLINE_FIXTURE_ONLY; financial backtest BLOCKED',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group();g.add_argument('--symbols',nargs='+',choices=ALIASES);g.add_argument('--all',action='store_true');g.add_argument('--offline',action='store_true')
    p.add_argument('--reconciliation-summary',type=Path);p.add_argument('--dataset-id');p.add_argument('--run-dir',type=Path,required=True)
    p.add_argument('--workers',type=int,choices=(1,2,3,4),default=1);p.add_argument('--step',type=int,default=100);p.add_argument('--resume',action='store_true')
    p.add_argument('--export',choices=MODES,default='compact');p.add_argument('--gzip-level',type=int,choices=range(1,10),default=6);p.add_argument('--review-samples',type=int,default=100)
    a=p.parse_args()
    if a.step<1 or a.review_samples<0:p.error('positive step and nonnegative sample count required')
    if a.offline:offline(a.run_dir);return
    if not a.reconciliation_summary or not a.dataset_id:p.error('historical run requires --reconciliation-summary and --dataset-id')
    aliases=list(ALIASES if a.all else dict.fromkeys(a.symbols or PILOT))
    expected=expected_inputs(a.reconciliation_summary,a.dataset_id,aliases)
    if 'ES.c.0' in aliases:
        original=fixtures()['original_manifest']
        if a.dataset_id!=original['dataset_id'] or expected['ES.c.0']!=original['expected']['ES.c.0']:
            raise ValueError('ES frozen dataset differs from archived 64-case input; cannot reproduce')
        if pd.__version__!=original['pandas']:
            print(f"ES source archive used pandas {original['pandas']}; current pandas {pd.__version__}. Exact reproduction may differ; no tolerance change.",flush=True)
    evidence=evidence_load()
    config=dict(version=VERSION,source=source(),dataset_id=a.dataset_id,expected=expected,aliases=aliases,step=a.step,tolerance=TOLERANCE,
                export=a.export,gzip_level=a.gzip_level,review_samples=a.review_samples,baseline_sha256=digest(Path(__file__).with_name('evidence')/'es_v1_baseline.json.gz'),summary_sha256=digest(a.reconciliation_summary),evidence=evidence['hashes'],inherited_evidence=evidence['inherited_hashes'],python=sys.version,pandas=pd.__version__,numpy=np.__version__)
    folder=a.run_dir;folder.mkdir(parents=True,exist_ok=True);lock=folder/'run.lock'
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd)
    started=time.perf_counter();done={};failures={}
    try:
        manifest=folder/'manifest.json'
        if manifest.exists() and (not a.resume or read(manifest)!=config):raise ValueError('use matching resume config or new directory')
        atomic(manifest,config)
        def summary():
            checks=[r['numerical_checks'] for r in done.values()]
            completed=len(done)==len(aliases)
            # Numerical results never authorize trading or resolve historical evidence.
            totals={k:sum(x[k] for x in checks) for k in checks[0]} if checks else {}
            es=done.get('ES.c.0')
            gates=dict(all_requested_instruments_completed=completed,all_16_instruments_completed=completed and set(aliases)==set(ALIASES),
                       stable_numerical_equivalence_on_compared_rows=completed and totals.get('stable_stream_over_tolerance')==0 and totals.get('stable_stream_finite_pairs',0)>0,
                       all_matrix_combinations_executed=completed and totals.get('matrix_combinations')==64*len(aliases),
                       all_indicator_fields_have_finite_coverage=completed and totals.get('no_finite_fields')==0,
                       sampled_strategy_equivalence=completed and totals.get('stable_stream_strategy_differences')==0,
                       sampled_prefix_replay=completed and totals.get('prefix_checks',0)>0 and totals.get('prefix_failures')==0 and totals.get('prefix_strategy_failures')==0,
                       es_archive_adjudicated=bool(es and es['es_saved_cases']['counts']['stable_decimal_pass']==64),
                       es_historical_reproduced=bool(es and es['numerical_checks']['es_historical_seen']==es['numerical_checks']['es_historical_reproduced']==es['numerical_checks']['es_historical_decimal_pass']==64),
                       es_historical_exact_values_match=bool(es and es['numerical_checks']['es_historical_exact_pandas']==es['numerical_checks']['es_historical_exact_stream']==64),
                       es_v1_numerical_regression=bool(es and es.get('v1_regression',{}).get('passed')),historical_evidence_certified=False,financial_backtest_authorized=False)
            atomic(folder/'summary.json',dict(config=config,instruments=done,failures=failures,totals=totals,gates=gates,
                wall_elapsed_seconds=round(time.perf_counter()-started,3),status='EVIDENCE_REVIEW_ONLY' if completed else 'INCOMPLETE',**BLOCKED))
            export_csv(folder,done)
            review_zip(folder,done)
        summary()
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            fs={ex.submit(worker,str(folder),alias,config,a.resume):alias for alias in aliases}
            for f in as_completed(fs):
                alias=fs[f]
                try:r,reused=f.result();done[alias]=r;print(f'{"Resumed" if reused else "Completed"} {alias} ({len(done)}/{len(aliases)}) wall={time.perf_counter()-started:.1f}s',flush=True)
                except Exception as exc:failures[alias]=f'{type(exc).__name__}: {exc}';print(f'FAILED {alias}: {exc}',flush=True)
                summary()
        if failures:raise SystemExit('INCOMPLETE; financial backtest BLOCKED')
        print('EVIDENCE_REVIEW_ONLY; financial backtest BLOCKED',flush=True)
    finally:lock.unlink()
if __name__=='__main__':main()
