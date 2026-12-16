import argparse,csv,json
from datetime import datetime,timezone
from pathlib import Path
from .config import START,END,WARMUP
from .rollover_calendar import baseline,expected
from .rollover_audit import audit
from ..historical_engine.engine import stamp

def main():
    p=argparse.ArgumentParser(); g=p.add_mutually_exclusive_group(required=True);g.add_argument('--all',action='store_true');g.add_argument('--symbols',nargs='+');p.add_argument('--warmup',type=int,default=WARMUP);a=p.parse_args()
    if a.warmup<1:p.error('Warmup must be positive')
    base={r['alias']:r for r in baseline()['results']}; aliases=a.symbols or sorted(base)
    if len(set(aliases))!=len(aliases) or set(aliases)-base.keys():p.error('Unknown or duplicate alias')
    from database.connection_pool import get_pool,close_pool
    report=dict(status='INCOMPLETE',warmup=a.warmup,start=START,end=END,results=[],limitations=['Observed gaps include time and contract differences; not executable spreads','No actual position execution or indicator calculations','Exchange specifications and calendars unverified'])
    path=Path('logs/validation')/('rollover-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
            for alias in aliases:
                r=audit(c,alias,stamp(START),stamp(END),a.warmup); b=base[alias];r['match']=expected(r)==expected(b) and r['segments']==len(b['rollovers'])+1 and r['counts'].get('bars')==b['counts']['bars'] and r['counts'].get('definition_CANDIDATE')==b['counts']['bars'];report['results'].append(r);print(alias,r['counts'],'segments',r['segments'],'rollovers',len(r['rollovers']),'match',r['match'],flush=True)
        report['status']='RESEARCH_AUDIT_COMPLETE' if all(r['match'] for r in report['results']) else 'BASELINE_MISMATCH'
    except Exception as e:report['error']=repr(e);raise
    finally:
        close_pool();path.with_suffix('.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
        fields=['alias','observed_at','old_identity','new_identity','old_bar','new_bar','old_close','new_open','gap','research_offset','position_probe']
        with path.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(e for r in report['results'] for e in r['rollovers'])
        print('Reports:',path)
    if report['status']!='RESEARCH_AUDIT_COMPLETE':raise SystemExit(1)
if __name__=='__main__':main()
