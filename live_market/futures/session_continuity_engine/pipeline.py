import argparse, csv, gzip, hashlib, json, os, time, sys
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from datetime import datetime, timezone
from .audit import Cache,historical,old,registry
from ..strategy_equivalence_engine import replay

def atomic(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf-8');os.replace(tmp,path)
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def fingerprint():
    root=Path(replay.__file__).parent.parent
    files=sorted(p for p in root.rglob('*') if p.is_file() and p.suffix in ('.py','.json') and '__pycache__' not in p.parts)
    return hashlib.sha256(json.dumps([(str(p.relative_to(root)),digest(p)) for p in files]).encode()).hexdigest()
def targets():
    import pandas as pd
    t=json.loads(Path(replay.__file__).with_name('targets.json').read_text());r={(x['alias'],x['policy'],pd.Timestamp(x['ts']).isoformat()):x for x in t}
    if len(r)!=46:raise ValueError('expected 46 targets')
    return r

def paths(folder,alias,compression):
    return folder/(alias+'.json'),folder/(alias+'.anomalies.jsonl'+('.gz' if compression else ''))
def load_done(folder,alias,config):
    p,a=paths(folder,alias,config['gzip'])
    if not p.exists():return None
    r=json.loads(p.read_text());
    if r['config']!=config or r['alias']!=alias or not a.exists() or digest(a)!=r['anomaly_sha256']:raise ValueError('checkpoint mismatch: '+alias)
    return r

def worker(folder,alias,config):
    from database.connection_pool import get_pool,close_pool
    folder=Path(folder);p,a=paths(folder,alias,config['gzip']);tmp=a.with_suffix(a.suffix+'.tmp');start=time.monotonic();cpu=time.process_time();cache=Cache(config['cache_rows']);emitted=0
    print('START',alias,'PID',os.getpid(),flush=True)
    try:
        opener=gzip.open if config['gzip'] else open
        with opener(tmp,'wt',encoding='utf-8') as f:
            def emit(x):
                nonlocal emitted
                if config['anomalies']=='none' or (config['anomalies']=='signals' and x['kind']=='numeric'):return
                f.write(json.dumps(x,allow_nan=False,default=str)+'\n');emitted+=1
            with get_pool().connection() as c:
                c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
                r=historical(c,alias,targets(),emit,config['step'],cache,config['aggregation_step'])
        os.replace(tmp,a)
        result=dict(alias=alias,config=config,historical=r,elapsed=time.monotonic()-start,cpu_seconds=time.process_time()-cpu,cache_hits=cache.hits,cache_misses=cache.misses,emitted=emitted,anomaly_sha256=digest(a))
        atomic(p,result);return result
    finally:close_pool()

def summary(folder,config,aliases,done,elapsed):
    hist={a:done[a]['historical'] for a in aliases if a in done}
    ok=all(x['bars'] and all(x['comparisons'][n].get('eligible',0)==v['eligible'] for n,v in x['policy_counts'].items()) for x in hist.values())
    baseline=json.loads((Path(__file__).parent.parent/'historical_certification_engine'/'baseline.json').read_text())
    checks={a: x['bars']==baseline['3'][a]['bars'] and all(x['policy_counts'][str(n)]==baseline[str(n or 3)][a]['policies']['diagnostic' if n else 'strict'] for n in (0,1,3,5)) for a,x in hist.items()}
    ok=ok and all(checks.values())
    r=dict(baseline_match=checks,status=('DIAGNOSTIC_COMPLETE' if ok else 'REGRESSION_MISMATCH') if len(done)==len(aliases) else 'INCOMPLETE',financial_backtest='BLOCKED',dataset_accepted=False,production_equivalence=False,config=config,historical=hist,invocation_elapsed=elapsed,completed_worker_seconds=sum(x['elapsed'] for x in done.values()),completed_cpu_seconds=sum(x['cpu_seconds'] for x in done.values()),performance={a:{k:done[a][k] for k in ('elapsed','cpu_seconds','cache_hits','cache_misses','emitted')} for a in done})
    atomic(folder/'summary.json',r)
    tmp=folder/'summary.csv.tmp'
    with tmp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['alias','policy','metric','count'])
        for a,x in hist.items():
            for n,v in x['comparisons'].items():
                for k,count in v.items():w.writerow([a,n,k,count])
    os.replace(tmp,folder/'summary.csv');return r

def monitor():
    try:
        import psutil
        p=psutil.Process();children=p.children(recursive=True);return ' worker RSS MiB='+str(round(sum(x.memory_info().rss for x in children)/1048576))+' system CPU%='+str(psutil.cpu_percent())
    except (ImportError,OSError):return ''
    except Exception:return ''

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=old.ALIASES);p.add_argument('--step',type=int,default=100);p.add_argument('--aggregation-step',type=int,default=1000);p.add_argument('--workers',type=int,choices=[1,2,4],default=2);p.add_argument('--resume',action='store_true');p.add_argument('--run-dir',type=Path,default=Path('logs/validation/session-continuity-v1'));p.add_argument('--dataset-id',required=True,help='Immutable local dataset/backup identifier; change if DB changes');p.add_argument('--cache-rows',type=int,default=50000);p.add_argument('--anomalies',choices=['all'],default='all');p.add_argument('--gzip',action='store_true');a=p.parse_args()
    if a.step<1 or a.cache_rows<0 or a.aggregation_step<0:p.error('invalid step/cache')
    aliases=list(dict.fromkeys(a.symbols or old.ALIASES));folder=a.run_dir;folder.mkdir(parents=True,exist_ok=True);lock=folder/'RUNNING.lock'
    config=dict(evidence_registry=registry(),version='session-continuity-v1',aggregation_step=a.aggregation_step,step=a.step,aliases=aliases,dataset_id=a.dataset_id,source=fingerprint(),production_sources={n:digest(Path(replay.__file__).parent.parent/n) for n in ('futures_timeframes.py','futures_trade_signals.py','futures_analysis.py','futures_signals.py')},python=sys.version,pandas=replay.pd.__version__,cache_rows=a.cache_rows,anomalies=a.anomalies,gzip=a.gzip)
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
    try:
        manifest=folder/'manifest.json'
        if manifest.exists():
            if not a.resume or json.loads(manifest.read_text())!=config:raise ValueError('existing run: use matching --resume or new --run-dir')
        else:atomic(manifest,config)
        done={x:r for x in aliases if (r:=load_done(folder,x,config)) is not None};start=time.monotonic();initial=len(done);summary(folder,config,aliases,done,0)
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            pending={pool.submit(worker,str(folder),x,config):x for x in aliases if x not in done}
            while pending:
                ready,_=wait(pending,timeout=30,return_when=FIRST_COMPLETED)
                for f in ready:
                    x=pending.pop(f);f.result();done[x]=load_done(folder,x,config);summary(folder,config,aliases,done,time.monotonic()-start)
                elapsed=time.monotonic()-start;n=len(done)-initial;eta=elapsed*(len(aliases)-len(done))/n if n else None
                print(f'{len(done)}/{len(aliases)} completed; elapsed {elapsed:.0f}s; ETA '+(f'{eta:.0f}s' if eta is not None else 'unknown')+monitor(),flush=True)
        r=summary(folder,config,aliases,done,time.monotonic()-start);print(r['status'],folder,flush=True);return 0 if r['status']=='DIAGNOSTIC_COMPLETE' else 1
    finally:lock.unlink(missing_ok=True)
if __name__=='__main__':raise SystemExit(main())
