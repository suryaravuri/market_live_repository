import argparse,json,gzip,os,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from .registry import acquire,load,sha
from .audit import audit
from ..historical_evidence_certification_engine_v2 import registry as prior
from ..historical_evidence_certification_engine_v2.audit import START,END
def digest(p):return sha(p.read_bytes())
def atomic(p,obj):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf8');os.replace(t,p)
def fingerprint():
    root=Path(__file__).parent.parent
    return sha(json.dumps([(str(p.relative_to(root)),digest(p)) for p in sorted(root.rglob('*')) if p.is_file() and p.suffix in ('.py','.json')]).encode())

def worker(folder,alias,config):
    from database.connection_pool import get_pool,close_pool
    from ..historical_engine.reader import candles
    from ..historical_engine.engine import stamp
    folder=Path(folder); p=folder/(alias+'.json'); a=folder/(alias+'.gaps.jsonl.gz'); tmp=a.with_suffix('.tmp')
    try:
        with get_pool().connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');conn.execute("SET LOCAL statement_timeout='15min'")
            with gzip.open(tmp,'wt',encoding='utf8') as f:
                r=audit(candles(conn,alias,stamp(START),stamp(END)),alias,config['approvals'],lambda x:f.write(json.dumps(x)+'\n'))
        os.replace(tmp,a); result=dict(alias=alias,config=config,result=r,anomaly_sha256=digest(a));atomic(p,result);atomic(folder/(alias+'.checkpoint.json'),{'report_sha256':digest(p)});return result
    finally:close_pool()

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--acquire',action='store_true');g.add_argument('--offline',action='store_true');g.add_argument('--symbols',nargs='+',choices=['ES.c.0','MNG.c.0','NG.c.0']);p.add_argument('--evidence-dir',type=Path,default=Path('data/evidence/acquisition-v1'));p.add_argument('--run-dir',type=Path,default=Path('logs/validation/acquisition-v1'));p.add_argument('--dataset-id');p.add_argument('--workers',type=int,choices=[1,2,4],default=2);p.add_argument('--resume',action='store_true');a=p.parse_args()
    if a.acquire: print(json.dumps(acquire(a.evidence_dir),indent=2));return
    approved=load(a.evidence_dir); inherited=prior.load(); folder=a.run_dir;folder.mkdir(parents=True,exist_ok=True)
    if a.symbols and not a.dataset_id:p.error('dataset id required')
    config=dict(version=1,source=fingerprint(),dataset_id=a.dataset_id,aliases=list(dict.fromkeys(a.symbols or [])),approvals=approved,inherited=inherited['hashes']);lock=folder/'RUNNING.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd)
    try:
        m=folder/'manifest.json'
        if m.exists() and (not a.resume or json.loads(m.read_text())!=config):raise ValueError('manifest mismatch')
        atomic(m,config);done={}
        def summary():atomic(folder/'summary.json',dict(config=config,instruments=done,status='EVIDENCE_REVIEW_ONLY' if len(done)==len(config['aliases']) else 'INCOMPLETE',dataset_accepted=False,production_equivalence=False,financial_backtest='BLOCKED',historical_verified=False))
        for s in config['aliases']:
            k=folder/(s+'.checkpoint.json');p=folder/(s+'.json');f=folder/(s+'.gaps.jsonl.gz')
            if k.exists():
                if digest(p)!=json.loads(k.read_text())['report_sha256']:raise ValueError('report hash')
                r=json.loads(p.read_text());
                if r['config']!=config or r['alias']!=s or digest(f)!=r['anomaly_sha256']:raise ValueError('checkpoint mismatch')
                done[s]=r
        summary()
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            fs={pool.submit(worker,str(folder),s,config):s for s in config['aliases'] if s not in done}
            for f in as_completed(fs):done[fs[f]]=f.result();summary();print('Completed',fs[f],flush=True)
        print('EVIDENCE_REVIEW_ONLY; financial backtest BLOCKED')
    finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main()
