import argparse,csv,json
from datetime import datetime,timezone
from pathlib import Path
from .config import START,END
from .spec_registry import load

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+');p.add_argument('--start',default=START);p.add_argument('--end',default=END);a=p.parse_args()
    from ..historical_engine.engine import stamp
    from .historical_audit import audit
    from database.connection_pool import get_pool,close_pool
    specs=load();start,end=stamp(a.start),stamp(a.end)
    if start>=end:p.error('Invalid range')
    aliases=a.symbols or ['ES.c.0','MES.c.0','NQ.c.0','MNQ.c.0','YM.c.0','MYM.c.0','RTY.c.0','M2K.c.0','GC.n.0','MGC.v.0','SI.n.0','SIL.n.0','CL.c.0','MCL.c.0','NG.c.0','MNG.c.0']
    if len(set(aliases))!=len(aliases) or any(x.split('.')[0] not in specs for x in aliases):p.error('Invalid aliases')
    report=dict(status='INCOMPLETE',start=a.start,end=a.end,registry=specs,results=[],financial_backtest='BLOCKED')
    path=Path('logs/validation')/('contract-spec-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
            for alias in aliases:
                r=audit(c,alias,specs[alias.split('.')[0]],start,end);report['results'].append(r);print(r,flush=True)
        report['status']='RESEARCH_AUDIT_COMPLETE' if all(r.get('bars') for r in report['results']) else 'EMPTY_RANGE'
    except Exception as e:report['error']=str(e);raise
    finally:
        close_pool();path.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        fields=sorted({k for r in report['results'] for k in r})
        with path.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(report['results'])
        print('Reports:',path)
    if report['status']!='RESEARCH_AUDIT_COMPLETE':raise SystemExit(1)
if __name__=='__main__':main()
