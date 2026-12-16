"""Read-only frozen dataset pilot. Resume validates current candle content."""
import argparse, gzip, hashlib, json, os, sys, io
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from .audit import audit,encode,START,END,index,fingerprint,BLOCKED
from ..historical_data_reconciliation_engine.audit import FIELDS
from ..historical_evidence_certification_engine_v2.registry import load
ALIASES=('ES.c.0','GC.n.0','CL.c.0','NG.c.0','MNG.c.0')
def digest(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atomic(p,x):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(encode(x),encoding='utf8');os.replace(t,p)
def read(p):return json.loads(p.read_text(encoding='utf8'))
def source():
    root=Path(__file__).resolve().parent.parent;h=hashlib.sha256()
    for p in sorted(root.rglob('*')):
        if p.suffix in ('.py','.json'):h.update(str(p.relative_to(root)).encode()+b'\0'+bytes.fromhex(digest(p)))
    return h.hexdigest()
def fetch(alias):
    from database.connection_pool import get_pool,close_pool
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
            with c.cursor(name='event_bars') as cur:
                cur.itersize=5000
                cur.execute(f"SELECT {','.join(FIELDS)} FROM futures.candles WHERE alias=%s AND replace(left(ts,19),'T',' ') >= %s AND replace(left(ts,19),'T',' ') < %s ORDER BY ts,publisher_id,instrument_id",(alias,START[:10]+' 00:00:00',END[:10]+' 00:00:00'))
                rows=[dict(zip(FIELDS,r)) for r in cur]
        return rows
    finally:close_pool()
def verify(folder,alias,config):
    p=folder/(alias+'.json');q=folder/(alias+'.checkpoint.json');a=folder/(alias+'.jsonl.gz')
    if not q.exists():return None
    cp=read(q)
    if cp!={'report':digest(p),'events':digest(a)}:raise ValueError('checkpoint hash mismatch '+alias)
    r=read(p)
    if r['config']!=config or r['alias']!=alias:raise ValueError('checkpoint config mismatch')
    return r
def worker(folder,alias,config,resume):
    folder=Path(folder);rows=fetch(alias);h=fingerprint(index(rows));expected=config['expected'][alias]
    if h!=expected['sha256'] or len(rows)!=expected['rows']:raise ValueError('frozen dataset mismatch '+alias)
    if resume:
        r=verify(folder,alias,config)
        if r is not None:return r
    p=folder/(alias+'.json');a=folder/(alias+'.jsonl.gz');t=a.with_suffix('.tmp')
    with t.open('wb') as stream, gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0) as gz, io.TextIOWrapper(gz,encoding='utf8') as f:r=audit(rows,alias,lambda x:f.write(encode(x)+'\n'),config['step'])
    os.replace(t,a);r.update(alias=alias,config=config,input_sha256=h);atomic(p,r);atomic(folder/(alias+'.checkpoint.json'),{'report':digest(p),'events':digest(a)});return r
def main():
    p=argparse.ArgumentParser();p.add_argument('--symbols',nargs='+',choices=ALIASES,default=list(ALIASES));p.add_argument('--reconciliation-summary',type=Path,required=True);p.add_argument('--dataset-id',required=True);p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--workers',type=int,choices=(1,2),default=2);p.add_argument('--step',type=int,default=100);p.add_argument('--resume',action='store_true');a=p.parse_args()
    if a.step<1:p.error('positive step required')
    s=read(a.reconciliation_summary);aliases=list(dict.fromkeys(a.symbols));expected={}
    if s['config']['dataset_id']!=a.dataset_id:raise ValueError('dataset id mismatch')
    for alias in aliases:
        r=s['instruments'][alias]['comparison']
        if not r['equal'] or r['left_sha256']!=r['right_sha256']:raise ValueError('reconciliation not equal')
        expected[alias]={'sha256':r['right_sha256'],'rows':r['right_rows']}
    import pandas as pd
    evidence=load();config=dict(version=2,source=source(),dataset_id=a.dataset_id,expected=expected,step=a.step,summary_sha256=digest(a.reconciliation_summary),evidence=evidence['hashes'],python=sys.version,pandas=pd.__version__)
    folder=a.run_dir;folder.mkdir(parents=True,exist_ok=True);lock=folder/'run.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd)
    try:
        manifest=folder/'manifest.json'
        if manifest.exists() and (not a.resume or read(manifest)!=config):raise ValueError('use matching resume configuration or new directory')
        atomic(manifest,config);done={}
        def summary():atomic(folder/'summary.json',dict(config=config,instruments=done,status='EVIDENCE_REVIEW_ONLY' if len(done)==len(aliases) else 'INCOMPLETE',**BLOCKED))
        summary()
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            fs={ex.submit(worker,str(folder),alias,config,a.resume):alias for alias in aliases}
            for f in as_completed(fs):done[fs[f]]=f.result();summary();print('Completed',fs[f],flush=True)
        print('EVIDENCE_REVIEW_ONLY; financial backtest BLOCKED')
    finally:lock.unlink()
if __name__=='__main__':main()
