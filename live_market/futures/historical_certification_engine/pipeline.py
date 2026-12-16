import argparse,csv,json
from pathlib import Path
from datetime import datetime,timezone
from ..session_calendar_engine.config import ALIASES,START,END
from .evidence import registry

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+',choices=ALIASES);g.add_argument('--evidence-only',action='store_true');a=p.parse_args()
    baseline=json.loads(Path(__file__).with_name('baseline.json').read_text());report=dict(status='INCOMPLETE',evidence=registry(),results=[],financial_backtest='BLOCKED',dataset_accepted=False)
    path=Path('logs/validation')/('historical-certification-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));path.parent.mkdir(parents=True,exist_ok=True)
    try:
        if a.evidence_only:report['status']='EVIDENCE_REVIEW_ONLY'
        else:
            from database.connection_pool import get_pool,close_pool
            from ..historical_engine.engine import stamp
            from ..contract_spec_engine.spec_registry import load
            from .audit import audit
            try:
                with path.with_suffix('.anomalies.jsonl').open('w',encoding='utf-8') as f, get_pool().connection() as c:
                    c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
                    specs=load()
                    for alias in dict.fromkeys(a.symbols or ALIASES):
                        r=audit(c,alias,specs[alias.split('.')[0]],stamp(START),stamp(END),baseline,lambda x:f.write(json.dumps(x,default=str)+'\n'));report['results'].append(r);print(alias,r['gates'],flush=True)
                report['status']='DIAGNOSTIC_COMPLETE' if all(r['gates']['regression'] and r['gates']['indicator_replay'] for r in report['results']) else 'REGRESSION_OR_INDICATOR_FAILURE'
            finally:close_pool()
    except Exception as e:report['error']=str(e);raise
    finally:
        path.with_suffix('.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
        with path.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(['alias','gate','passed']);w.writerows((r['alias'],k,v) for r in report['results'] for k,v in r['gates'].items())
        print('Reports:',path)
    if report['status']=='REGRESSION_OR_INDICATOR_FAILURE':raise SystemExit(1)
if __name__=='__main__':main()
