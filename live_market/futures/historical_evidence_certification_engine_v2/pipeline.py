import argparse,json,gzip,os,time,csv
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from .registry import load
from .audit import inventory,START,END
from ..historical_evidence_engine.pipeline import ALIASES,GATES
from ..session_continuity_engine.pipeline import atomic,digest,fingerprint

def worker(folder,alias,config):
    from database.connection_pool import get_pool,close_pool
    from ..historical_engine.reader import candles
    from ..historical_engine.engine import stamp
    folder=Path(folder); a=folder/(alias+'.gaps.jsonl.gz');tmp=a.with_suffix('.tmp');start=time.monotonic()
    try:
        with get_pool().connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');conn.execute("SET LOCAL statement_timeout='15min'")
            with gzip.open(tmp,'wt',encoding='utf8') as f:
                r=inventory(candles(conn,alias,stamp(START),stamp(END)),alias,lambda x:f.write(json.dumps(x)+'\n'))
        os.replace(tmp,a)
        result=dict(alias=alias,config=config,inventory=r,anomaly_sha256=digest(a),elapsed=time.monotonic()-start)
        atomic(folder/(alias+'.json'),result);atomic(folder/(alias+'.checkpoint.json'),{'report_sha256':digest(folder/(alias+'.json'))});return result
    finally:close_pool()

def resume(folder,alias,config):
    p=folder/(alias+'.json');k=folder/(alias+'.checkpoint.json');a=folder/(alias+'.gaps.jsonl.gz')
    if not k.exists():return None
    if digest(p)!=json.loads(k.read_text())['report_sha256']:raise ValueError('report hash mismatch')
    r=json.loads(p.read_text())
    if r['config']!=config or r['alias']!=alias or digest(a)!=r['anomaly_sha256']:raise ValueError('checkpoint mismatch')
    return r

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--offline',action='store_true');g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);p.add_argument('--workers',type=int,choices=(1,2,4),default=2);p.add_argument('--dataset-id');p.add_argument('--run-dir',type=Path,default=Path('logs/validation/evidence-v2'));p.add_argument('--resume',action='store_true');a=p.parse_args();e=load();aliases=list(dict.fromkeys(a.symbols or ALIASES));folder=a.run_dir;folder.mkdir(parents=True,exist_ok=True)
    if not a.offline and not a.dataset_id:p.error('--dataset-id required')
    config=dict(version=2,aliases=aliases,dataset_id=a.dataset_id,source=fingerprint(),evidence=e['hashes'],inherited=e['inherited_hashes'],offline=a.offline);lock=folder/'RUNNING.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd)
    try:
        m=folder/'manifest.json'
        if m.exists() and (not a.resume or json.loads(m.read_text())!=config):raise ValueError('manifest mismatch')
        atomic(m,config);done={};gates=[dict(alias=s,gate=g,status='UNRESOLVED') for s in aliases for g in GATES]
        def summary():
            atomic(folder/'summary.json',dict(status='EVIDENCE_REVIEW_ONLY' if a.offline or len(done)==len(aliases) else 'INCOMPLETE',dataset_accepted=False,production_equivalence=False,financial_backtest='BLOCKED',evidence=e,config=config,instruments=done,gates=gates))
        if not a.offline:
            for s in aliases:
                r=resume(folder,s,config)
                if r:done[s]=r
            summary()
            with ProcessPoolExecutor(max_workers=a.workers) as pool:
                fs={pool.submit(worker,str(folder),s,config):s for s in aliases if s not in done}
                for f in as_completed(fs):done[fs[f]]=f.result();summary();print('Completed',fs[f],flush=True)
        summary()
        with (folder/'gates.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['alias','gate','status']);w.writeheader();w.writerows(gates)
        print('EVIDENCE_REVIEW_ONLY; financial backtest BLOCKED',folder)
    finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main()
