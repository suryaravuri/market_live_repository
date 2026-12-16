import argparse,csv,json
from pathlib import Path
from datetime import datetime,timezone
from ..session_calendar_engine.config import ALIASES,START,END
from .schedule import evidence

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES)
    p.add_argument('--start',default=START);p.add_argument('--end',default=END);p.add_argument('--warmup',type=int,default=200);p.add_argument('--max-sessions',type=int,default=1);p.add_argument('--short-gap-minutes',type=int,default=3);p.add_argument('--allow-provisional',action='store_true');p.add_argument('--require-stats',action='store_true');a=p.parse_args()
    from ..historical_engine.engine import stamp
    from ..contract_spec_engine.spec_registry import load
    from database.connection_pool import get_pool,close_pool
    from .historical_audit import audit
    start,end=stamp(a.start),stamp(a.end)
    if start>=end or a.warmup<1 or a.max_sessions<0 or not 0<=a.short_gap_minutes<=60:p.error('Invalid settings')
    baseline=json.loads(Path(__file__).with_name('baseline.json').read_text());registry=load();report=dict(status='INCOMPLETE',settings=vars(a),evidence=evidence(),results=[],financial_backtest='BLOCKED')
    path=Path('logs/validation')/('session-calendar-v2-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.with_suffix('.anomalies.jsonl').open('w',encoding='utf-8') as f, path.with_suffix('.anomalies.csv').open('w',newline='',encoding='utf-8') as cf:
            fields='alias ts previous_ts identity trading_date session gap_minutes gap_classes rollover policies'.split();w=csv.DictWriter(cf,fieldnames=fields);w.writeheader()
            def emit(row):
                f.write(json.dumps(row)+'\n');w.writerow({k:json.dumps(v) if isinstance(v,(dict,list)) else v for k,v in row.items()})
            with get_pool().connection() as c:
                c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
                for alias in dict.fromkeys(a.symbols or ALIASES):
                    r=audit(c,alias,registry[alias.split('.')[0]],start,end,a,emit);b=baseline[alias];r['baseline_match']=all(r.get(k,0)==b[k] for k in ('bars','rollovers')) if (start,end)==(stamp(START),stamp(END)) else None
                    report['results'].append(r);print(alias,r['bars'],r.get('rollovers',0),r['baseline_match'],{k:(v.get('eligible',0),v.get('blocked',0)) for k,v in r['policies'].items()},flush=True)
        report['status']='RESEARCH_AUDIT_COMPLETE' if all(r['bars'] and r['baseline_match'] is not False for r in report['results']) else 'BASELINE_OR_EMPTY_FAILURE'
    except Exception as e:report['error']=str(e);raise
    finally:
        close_pool();path.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        rows=[]
        for r in report['results']:
            for name,v in r['policies'].items():rows.append({**{k:x for k,x in r.items() if k!='policies'},'policy':name,**{'policy_'+k:x for k,x in v.items()}})
        with path.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=sorted({k for r in rows for k in r}));w.writeheader();w.writerows(rows)
        print('Reports:',path)
    if report['status']!='RESEARCH_AUDIT_COMPLETE':raise SystemExit(1)
if __name__=='__main__':main()
