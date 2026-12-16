"""Historical research audit; no trades, provider requests or database writes."""
import argparse,json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .engine import Timeline,Definitions,Rollover,end_bar,stamp
from .quality import quality

def run(conn,alias,start,end,age):
    from .reader import candles,metadata
    states={}; counts=Counter(); rolls=Rollover(); transitions=[]
    for b in candles(conn,alias,start,end):
        identity=(b['publisher_id'],b['instrument_id']); ts=b['ts']; cutoff=end_bar(ts)
        if rolls.observe(alias,identity,ts):transitions.append({'observed_at':cutoff,'new_identity':identity,'action':'RESET_REQUIRED_NO_SYNTHETIC_FILL'})
        if identity not in states:
            d,s=metadata(conn,*identity);states[identity]=(Definitions(d),Timeline(s))
        d,s=states[identity]; definition=d.at(alias,ts);s.advance(cutoff)
        counts['bars']+=1;counts['definition_'+definition['status']]+=1
        for kind in ('OPEN_INTEREST','SETTLEMENT_PRICE'):counts[kind+'_'+s.latest(kind,age)['status']]+=1
        if quality(ts)['known_degraded']:counts['known_degraded_bars']+=1
    return {'alias':alias,'counts':dict(counts),'rollovers':transitions,'financial_backtest':'BLOCKED','calendar':'UNVERIFIED'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--all',action='store_true');p.add_argument('--symbols',nargs='+');p.add_argument('--start',default='2025-12-01T00:00:00Z');p.add_argument('--end',default='2026-12-05T00:00:00Z');p.add_argument('--max-age-hours',type=float,default=72);a=p.parse_args()
    if not a.all and not a.symbols:p.error('Use --all or --symbols')
    start,end=stamp(a.start),stamp(a.end)
    if start>=end or not 0<a.max_age_hours<10000:p.error('Invalid range or age')
    from database.connection_pool import get_pool,close_pool
    report={'start':a.start,'end':a.end,'max_age_hours':a.max_age_hours,'results':[],'status':'INCOMPLETE','limitations':['Exchange specifications and session calendars unverified','UTC elapsed age is diagnostic only','No execution simulation or provider completeness proof']}
    path=Path('logs/validation')/('historical-engine-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json');path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'")
            aliases=a.symbols or [r[0] for r in c.execute('SELECT DISTINCT alias FROM futures.candles ORDER BY alias')]
            for alias in aliases:
                r=run(c,alias,start,end,a.max_age_hours);report['results'].append(r);print(alias,r['counts'],flush=True)
            report['status']='RESEARCH_AUDIT_COMPLETE' if all(r['counts'].get('bars') for r in report['results']) and report['results'] else 'EMPTY_RANGE'
    except Exception as e:report['error']=str(e);raise
    finally:
        close_pool();path.write_text(json.dumps(report,indent=2,default=str),encoding='utf-8');print('Report:',path)
    if report['status']!='RESEARCH_AUDIT_COMPLETE':raise SystemExit(1)
if __name__=='__main__':main()
