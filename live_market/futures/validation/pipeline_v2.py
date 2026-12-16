"""Read-only V2 supplement to V1. No network provider clients or database writes."""
import argparse,csv,json,hashlib,time
from datetime import datetime,timezone
from .config import ROOT
from .pipeline import audit
from .rules_v2 import stamp,spec,enum_map

def run(c,out,cache):
    def add(check,status,detail):
        out.append(dict(check=check,status=status,detail=detail));print(status,check,str(detail)[:300],flush=True)
    def q(s,p=()):return c.execute(s,p).fetchall()
    old=audit(c)
    superseded={'statistics_events first candle PIT missing','first candle lifecycle/tick/multiplier exceptions','statistics enum mapping','OPEN_INTEREST','SETTLEMENT_PRICE','revision preservation proof'}
    for r in old:
        if r['check'] in superseded:r={**r,'status':'INFO','check':'V1 diagnostic: '+r['check']}
        out.append(r)
    if any(r['status']=='FAIL' for r in out):return
    from databento_dbn import StatType,StatUpdateAction
    types=enum_map(StatType,[r[0] for r in q('SELECT DISTINCT stat_type FROM futures.statistics_events')]); actions=enum_map(StatUpdateAction,[r[0] for r in q('SELECT DISTINCT update_action FROM futures.statistics_events')])
    add('enum mapping','FAIL' if 'UNKNOWN' in list(types.values())+list(actions.values()) else 'PASS',{'types':types,'actions':actions})
    contracts=q('SELECT alias,publisher_id,instrument_id,min(ts),max(ts),count(*) FROM futures.candles GROUP BY 1,2,3 ORDER BY 1,2,3')
    readiness=[]
    for alias,p,i,first,last,n in contracts:
        a,b=stamp(first),stamp(last); problems=[]; resolved=[]
        defs=q('SELECT ts_recv,ts_event,activation,expiration,asset,exchange,currency,unit_of_measure,unit_of_measure_qty,min_price_increment,contract_multiplier,security_update_action FROM futures.contract_definitions WHERE publisher_id=%s AND instrument_id=%s',(p,i))
        eligible=[]
        for d in defs:
            try:
                available=max(stamp(d[0]),stamp(d[1]))
                if available<=b:eligible.append((available,d))
            except ValueError:problems.append('invalid definition timestamp')
        before=[x for x in eligible if x[0]<=a]; later=[x for x in eligible if x[0]>a]
        if not before:problems.append('no initial definition')
        selected=([x for x in before if x[0]==max(y[0] for y in before)] if before else [])+later
        for _,d in selected:
            try:
                if stamp(d[2])>a or stamp(d[3])<=b:raise ValueError('lifecycle bounds')
                if d[11] not in ('A','M','ADD','MODIFY'):raise ValueError('unverified definition action '+str(d[11]))
                resolved.append(spec(alias,*d[4:11]))
            except (ValueError,ArithmeticError,TypeError) as e:problems.append(str(e))
        stats={}
        for name,field in [('OPEN_INTEREST','quantity'),('SETTLEMENT_PRICE','price')]:
            ids=[k for k,v in types.items() if v==name]
            rows=q(f'SELECT ts_recv,ts_event,ts_ref,update_action,sequence,{field} FROM futures.statistics_events WHERE publisher_id=%s AND instrument_id=%s AND stat_type=ANY(%s)',(p,i,ids))
            events=[]; invalid=0
            for recv,event,ref,action,seq,val in rows:
                try:
                    avail=max(stamp(recv),stamp(event)); ref=stamp(ref)
                    act=actions.get(action,'UNKNOWN')
                    if act not in ('NEW','DELETE') or (act=='NEW' and (val is None or (field=='quantity' and val<0))):raise ValueError('payload')
                    events.append((avail,ref,seq,act,val))
                except (ValueError,TypeError):invalid+=1
            events.sort(key=lambda x:(x[0],x[1],x[2] if x[2] is not None else -1))
            state={}; initial=None; conflicts=0; seen={}; first_valid=None
            for avail,ref,seq,act,val in events:
                if avail>b:break
                key=(avail,ref,seq)
                if key in seen and seen[key]!=(act,val):conflicts+=1
                seen[key]=(act,val)
                if ref>avail:invalid+=1;continue
                if act=='DELETE':state.pop(ref,None)
                else:state[ref]=(avail,val);first_valid=first_valid or avail
                if avail<=a:initial=dict(state)
            latest=max(state) if state else None
            stats[name]={'records':len(rows),'invalid':invalid,'ambiguous_order':conflicts,'first_valid_available':first_valid,'available_at_first_candle':bool(initial),'active_reporting_periods_at_last_candle':len(state),'latest_reporting_timestamp':latest,'latest_age_days':(datetime.fromisoformat(b[:19])-datetime.fromisoformat(latest[:19])).total_seconds()/86400 if latest else None,'readiness':'BLOCKED_PENDING_PER_BAR_FRESHNESS_AND_REVISION_VALIDATION'}
        readiness.append(dict(alias=alias,publisher_id=p,instrument_id=i,first=a,last=b,candles=n,issues=sorted(set(problems)),specification=resolved[0] if resolved and not problems else None,price_research='PRELIMINARY',pnl='BLOCKED' if problems else 'CANDIDATE_PENDING_EXCHANGE_VERIFICATION',statistics=stats))
    add('contract readiness','WARN',readiness)
    # Exact source membership: stream each cache batch, query by indexed receive identity in chunks.
    # No staging tables, including temporary tables, are created.
    ledger=q('SELECT job,rows FROM futures.metadata_download_batches WHERE status=%s',('complete',)); results=[]
    from psycopg import sql
    for job,expected in ledger:
        params=json.loads(job); table={'definition':'contract_definitions','statistics':'statistics_events'}.get(params.get('schema'))
        path=cache/(hashlib.sha256(job.encode()).hexdigest()+'.jsonl')
        if not table or not path.is_file():results.append({'job':params,'status':'MISSING_CACHE'});continue
        cols=q('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',('futures',table)); names=[x[0] for x in cols]; idx=[names.index(x) for x in ('publisher_id','instrument_id','ts_recv')]
        query=sql.SQL('SELECT {} FROM {} WHERE (publisher_id,instrument_id,ts_recv) IN (SELECT * FROM unnest(%s::bigint[],%s::bigint[],%s::text[]))').format(sql.SQL(',').join(map(sql.Identifier,names)),sql.Identifier('futures',table))
        total=missing=0; digest=hashlib.sha256()
        def check(batch):
            found={tuple(r) for r in q(query,tuple([r[j] for r in batch] for j in idx))};return sum(tuple(r) not in found for r in batch)
        with path.open('rb') as f:
            batch=[]
            for line in f:
                digest.update(line); row=json.loads(line)
                if len(row)!=len(names):raise ValueError('Cache column count mismatch')
                batch.append(row);total+=1
                if len(batch)>=2000:missing+=check(batch);batch=[]
            if batch:missing+=check(batch)
        result={'job':params,'rows':total,'expected':expected,'missing_rows':missing,'sha256':digest.hexdigest(),'status':'PASS' if total==expected and missing==0 else 'FAIL'};results.append(result);print('Cache',params.get('start'),result['status'],flush=True)
    add('cache source membership','FAIL' if any(r['status']=='FAIL' for r in results) else 'WARN' if any(r['status']!='PASS' for r in results) else 'PASS',results)
    add('acceptance limitations','WARN','Cache membership is one-way, legacy batches may lack cache; no proof of complete provider history. Exchange references, per-bar freshness, trading calendars and event ordering require further validation.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--all',action='store_true',required=True);p.add_argument('--cache-dir',type=__import__('pathlib').Path,default=ROOT/'data/live/futures/metadata_cache_v2');a=p.parse_args()
    from database.connection_pool import get_pool,close_pool
    out=[]
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY');c.execute("SET LOCAL statement_timeout='15min'");run(c,out,a.cache_dir)
    except Exception as e:out.append(dict(check='execution',status='FAIL',detail=type(e).__name__+': '+str(e)))
    finally:close_pool()
    folder=ROOT/'logs/validation';folder.mkdir(parents=True,exist_ok=True);base=folder/('metadata-v2-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    base.with_suffix('.json').write_text(json.dumps(out,default=str,indent=2),encoding='utf-8')
    with base.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=['check','status','detail']);w.writeheader();w.writerows({**r,'detail':json.dumps(r['detail'],default=str)} for r in out)
    print('Reports:',base);return int(any(r['status']=='FAIL' for r in out))
if __name__=='__main__':raise SystemExit(main())
