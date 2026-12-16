import argparse,csv,json
from pathlib import Path
from datetime import datetime,timezone
from .config import ALIASES,START,END
from .calendar_registry import load

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);p.add_argument('--start',default=START);p.add_argument('--end',default=END);p.add_argument('--warmup',type=int,default=200);p.add_argument('--max-sessions',type=int,default=1);p.add_argument('--allow-provisional',action='store_true');p.add_argument('--require-stats',action='store_true');a=p.parse_args()
    from ..historical_engine.engine import stamp
    from ..contract_spec_engine.spec_registry import load as specs
    from database.connection_pool import get_pool,close_pool
    from .historical_audit import audit
    start,end=stamp(a.start),stamp(a.end)
    if start>=end or a.warmup<1 or a.max_sessions<0:p.error('Invalid settings')
    registry=specs();report=dict(status='INCOMPLETE',settings=vars(a),calendar=load(),results=[],financial_backtest='BLOCKED',historical_calendar_verified=False)
    path=Path('logs/validation')/('session-calendar-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
            for alias in a.symbols or ALIASES:
                r=audit(c,alias,registry[alias.split('.')[0]],start,end,a);report['results'].append(r);print(r,flush=True)
        report['status']='RESEARCH_AUDIT_COMPLETE' if all(r.get('bars') for r in report['results']) else 'EMPTY_RANGE'
    except Exception as e:report['error']=str(e);raise
    finally:
        close_pool();path.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        with path.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=sorted({k for r in report['results'] for k in r}));w.writeheader();w.writerows(report['results'])
        print('Reports:',path)
    if report['status']!='RESEARCH_AUDIT_COMPLETE':raise SystemExit(1)
if __name__=='__main__':main()
