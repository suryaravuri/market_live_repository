import argparse,csv,gzip,hashlib,json,os,sqlite3,sys
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor,as_completed
from contextlib import closing
from .audit import *
ALIASES = (
    'ES.c.0',
    'MES.c.0',
    'NQ.c.0',
    'MNQ.c.0',
    'YM.c.0',
    'MYM.c.0',
    'RTY.c.0',
    'M2K.c.0',
    'GC.n.0',
    'MGC.v.0',
    'SI.n.0',
    'SIL.n.0',
    'CL.c.0',
    'MCL.c.0',
    'NG.c.0',
    'MNG.c.0',
)
def digest(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atomic(p,obj):
    q=p.with_suffix(p.suffix+'.tmp');q.write_text(json.dumps(obj,indent=2,allow_nan=False,default=str),encoding='utf8');os.replace(q,p)
def sqlite_open(path):
    c=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;c.execute('PRAGMA query_only=ON');c.execute('BEGIN');return c
def manifests(c,pg=False):
    sql='SELECT job,start,"end",cost_units,status,rows FROM '+('futures.' if pg else '')+'history_download_batches ORDER BY job,start,"end"'
    return [list(r) for r in c.execute(sql)]
def batch_counts(c,pg=False):
    out=[]
    for job,a,b,cost,status,n in manifests(c,pg):
        parts=job.split('|'); aliases=parts[2].split(',') if len(parts)==5 else []
        if not aliases: out.append(dict(job=job,status='UNPARSEABLE_JOB'));continue
        ph='%s' if pg else '?'; table='futures.candles' if pg else 'candles'
        # Original manager stores UTC ISO timestamps; compare normalized first 19 characters.
        sql=f"SELECT COUNT(*) FROM {table} WHERE alias IN ({','.join([ph]*len(aliases))}) AND replace(substr(ts,1,19),'T',' ') >= {ph} AND replace(substr(ts,1,19),'T',' ') < {ph}"
        actual=c.execute(sql,(*aliases,utc(a).strftime('%Y-%m-%d %H:%M:%S'),utc(b).strftime('%Y-%m-%d %H:%M:%S'))).fetchone()[0]
        out.append(dict(job=job,start=a,end=b,status=status,received=n,database_rows=actual,count_match=status=='complete' and n==actual))
    return out
def read_sqlite(c,alias):
    return index(c.execute('SELECT '+','.join(FIELDS)+' FROM candles WHERE alias=? AND replace(substr(ts,1,19),\'T\',\' \')>=? AND replace(substr(ts,1,19),\'T\',\' \')<?',(alias,START[:10]+' 00:00:00',END[:10]+' 00:00:00')))
def read_pg(c,alias):
    norm = (
        "replace(left(ts,19),'T',' ') || '.' || "
        "rpad(coalesce(substring(ts from '[.]([0-9]+)'),''),9,'0')"
    )

    sql = (
        f"SELECT {','.join(FIELDS)} FROM futures.candles "
        f"WHERE alias=%s AND ({norm}) >= %s "
        f"AND ({norm}) < %s "
        f"ORDER BY ({norm}),publisher_id,instrument_id"
    )

    start = utc(START).strftime('%Y-%m-%d %H:%M:%S') + '.000000000'
    end = utc(END).strftime('%Y-%m-%d %H:%M:%S') + '.000000000'

    with c.cursor(name='reconciliation_bars') as cur:
        cur.itersize = 5000
        cur.execute(sql, (alias, start, end))
        names = [d.name for d in cur.description]
        return index(dict(zip(names, row)) for row in cur)
def cache_candidates(root):
    return [str(p.resolve()) for p in sorted(Path(root).rglob('*')) if p.is_file() and ('.dbn' in p.name.lower() or ('ohlcv' in p.name.lower() and p.suffix.lower() in ('.csv','.gz','.jsonl','.parquet')))]
def cache_compare(paths,alias,pg,emit):
    # Explicit normalized CSV only; no guessing DBN symbology or provenance.
    rows=[]
    for path in paths:
        with open(path,newline='',encoding='utf-8-sig') as f:
            r=csv.DictReader(f)
            if not set(FIELDS)<=set(r.fieldnames or []):raise ValueError('cache CSV requires canonical columns')
            rows.extend(x for x in r if x['alias']==alias and utc(START)<=utc(x['ts'])<utc(END))
    if not paths:return dict(status='NO_EXPLICIT_CACHE',vendor_completeness=False)
    d=index(rows); subset={k:v for k,v in pg.items() if k in d};result=compare(d,subset,emit)
    return dict(status='EXPLICIT_CACHE_RECORD_COMPARISON',result=result,pg_records_not_in_supplied_cache=len(pg.keys()-d.keys()),vendor_completeness=False)
def worker(folder,alias,config):
    from database.connection_pool import get_pool,close_pool
    from ..session_calendar_engine_v2.schedule import resolve
    from ..historical_evidence_acquisition_engine.registry import closed
    folder=Path(folder); p=folder/(alias+'.json'); a=folder/(alias+'.diff.jsonl.gz');tmp=a.with_suffix('.tmp')
    try:
        with closing(sqlite_open(config['sqlite'])) as sq,get_pool().connection() as pg:
            pg.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');pg.execute("SET LOCAL statement_timeout='15min'")
            left,right=read_sqlite(sq,alias),read_pg(pg,alias)
            with gzip.open(tmp,'wt',encoding='utf8') as f:
                emit=lambda r:f.write(json.dumps(r)+'\n')
                result=compare(left,right,emit);cache=cache_compare(config['cache_csv'],alias,right,lambda r:emit(dict(source='cache',**r)))
            identities=Counter(k[2:] for k in right); defs=[]
            for (pub,i),n in sorted(identities.items()):
                cur=pg.execute('SELECT * FROM futures.contract_definitions WHERE publisher_id=%s AND instrument_id=%s',(pub,i));names=[d.name for d in cur.description];records=[dict(zip(names,r)) for r in cur]
                defs.append(dict(publisher_id=pub,instrument_id=i,bars=n,raw_symbols=sorted({str(r.get('raw_symbol')) for r in records}),expiration_candidates=sorted({str(r.get('expiration')) for r in records}),definition_rows=len(records)))
            approvals=config['approvals'];root=alias.split('.')[0]; conflicts=sum(closed(approvals,root,utc(k[1]),utc(k[1])+timedelta(minutes=1)) for k in right)
            evidence=registry_status([r for r in approvals if r['root']==root],conflicts,0)
            # Export minute presence for synchronized comparison, hashed with checkpoint.
            presence=folder/(alias+'.presence.json');atomic(presence,[[*k] for k in sorted(right)])
            r=dict(alias=alias,config=config,comparison=result,cache=cache,identities=defs,hourly=hourly(right,alias,resolve),evidence=evidence,**BLOCKED)
        os.replace(tmp,a);r.update(diff_sha256=digest(a),presence_sha256=digest(presence));atomic(p,r);atomic(folder/(alias+'.checkpoint.json'),dict(report_sha256=digest(p)));return r
    finally:close_pool()
def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--offline',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);p.add_argument('--sqlite',type=Path,default=Path('data/live/futures/futures.db'));p.add_argument('--cache-root',type=Path,default=Path('data/live/futures'));p.add_argument('--cache-csv',type=Path,action='append',default=[]);p.add_argument('--evidence-dir',type=Path,default=Path('data/evidence/acquisition-v1'));p.add_argument('--run-dir',type=Path,default=Path('logs/validation/reconciliation-v1'));p.add_argument('--dataset-id');p.add_argument('--workers',type=int,choices=[1,2,3],default=2);p.add_argument('--resume',action='store_true');a=p.parse_args()
    from ..historical_evidence_acquisition_engine.registry import load
    from ..historical_evidence_certification_engine_v2.registry import load as prior
    approvals=load(a.evidence_dir); inherited=prior();folder=a.run_dir;folder.mkdir(parents=True,exist_ok=True)
    if a.offline:
        atomic(folder/'summary.json',dict(status='EVIDENCE_REVIEW_ONLY',cache_candidates=cache_candidates(a.cache_root),evidence=registry_status(approvals,0,0),**BLOCKED));return
    if not a.dataset_id:p.error('--dataset-id required')
    from database.connection_pool import get_pool,close_pool
    from ..historical_evidence_acquisition_engine.pipeline import fingerprint as source_fingerprint
    aliases=list(dict.fromkeys(a.symbols)); config=dict(version=1,source=source_fingerprint(),dataset_id=a.dataset_id,aliases=aliases,sqlite=str(a.sqlite.resolve()),sqlite_sha256=digest(a.sqlite),cache_csv=[str(x.resolve()) for x in a.cache_csv],cache_hashes=[digest(x) for x in a.cache_csv],approvals=approvals,evidence_hashes=inherited['hashes'],python=sys.version)
    if Path(str(a.sqlite)+'-wal').exists():raise ValueError('SQLite WAL present; use a quiescent snapshot')
    lock=folder/'RUNNING.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
    try:
        m=folder/'manifest.json'
        if m.exists() and (not a.resume or json.loads(m.read_text())!=config):raise ValueError('manifest mismatch')
        atomic(m,config);done={}
        with closing(sqlite_open(a.sqlite)) as sq,get_pool().connection() as pg:
            pg.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');pg.execute("SET LOCAL statement_timeout='15min'")
            batches=dict(manifests_equal=manifests(sq)==manifests(pg,True),sqlite=batch_counts(sq),postgres=batch_counts(pg,True))
            for s in aliases:
                k=folder/(s+'.checkpoint.json');rpath=folder/(s+'.json')
                if k.exists():
                    if digest(rpath)!=json.loads(k.read_text())['report_sha256']:raise ValueError('report hash')
                    r=json.loads(rpath.read_text())
                    if r['config']!=config or r['alias']!=s or digest(folder/(s+'.diff.jsonl.gz'))!=r['diff_sha256'] or digest(folder/(s+'.presence.json'))!=r['presence_sha256']:raise ValueError('checkpoint mismatch')
                    if fingerprint(read_pg(pg,s))!=r['comparison']['right_sha256']:raise ValueError('PostgreSQL content changed')
                    done[s]=r
        close_pool()
        def summary():
            sync=None
            if {'MNG.c.0','NG.c.0'}<=done.keys():
                from ..session_calendar_engine_v2.schedule import resolve
                ds=[{tuple(k):None for k in json.loads((folder/(s+'.presence.json')).read_text())} for s in ('MNG.c.0','NG.c.0')];sync=synchronized(*ds,resolve)
            atomic(folder/'summary.json',dict(status='EVIDENCE_REVIEW_ONLY' if len(done)==len(aliases) else 'INCOMPLETE',config=config,batches=batches,cache_candidates=cache_candidates(a.cache_root),instruments=done,synchronized=sync,**BLOCKED))
        summary()
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            fs={pool.submit(worker,str(folder),s,config):s for s in aliases if s not in done}
            for f in as_completed(fs):done[fs[f]]=f.result();summary();print('Completed',fs[f],flush=True)
        if digest(a.sqlite)!=config['sqlite_sha256'] or Path(str(a.sqlite)+'-wal').exists() or [digest(x) for x in a.cache_csv]!=config['cache_hashes']:
            atomic(folder/'summary.json',dict(status='INVALID_INPUT_CHANGED',**BLOCKED));raise ValueError('local inputs changed during run')
        print('EVIDENCE_REVIEW_ONLY; financial backtest BLOCKED')
    finally:close_pool();lock.unlink(missing_ok=True)
if __name__=='__main__':main()
