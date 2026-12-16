"""Read-only historical metadata audit. No provider client or production writes."""
import argparse,csv,json,time
from datetime import datetime,timezone
from .config import ROOT,EXPECTED,COLUMNS,DEGRADED

def audit(c):
    out=[]
    def add(name,status,detail):
        out.append(dict(check=name,status=status,detail=detail)); print(status,name, str(detail)[:400],flush=True)
    def q(sql,args=()):
        return c.execute(sql,args).fetchall()
    def count(name,sql,expected=0):
        n=q(sql)[0][0]; add(name,'PASS' if n==expected else 'FAIL',{'actual':n,'expected':expected})
    cols=q("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='futures'")
    missing={t:sorted(set(s.split())-{r[1] for r in cols if r[0]==t}) for t,s in COLUMNS.items()}; missing={t:v for t,v in missing.items() if v}
    add('required columns','FAIL' if missing else 'PASS',missing or cols)
    if missing:return out
    for t,n in EXPECTED.items():count(t+' baseline count',f'SELECT count(*) FROM futures.{t}',n)
    count('incomplete metadata checkpoints',"SELECT count(*) FROM futures.metadata_download_batches WHERE status IS DISTINCT FROM 'complete'")
    for t in ('contract_definitions','statistics_events'):
        count(t+' exact duplicate excess',f'SELECT count(*)-count(DISTINCT t) FROM futures.{t} t')
        add(t+' differing rows sharing receive identity','INFO',q(f'SELECT count(*) FROM (SELECT publisher_id,instrument_id,ts_recv FROM futures.{t} GROUP BY 1,2,3 HAVING count(DISTINCT {t})>1) x')[0][0])
        count(t+' null identity',f'SELECT count(*) FROM futures.{t} WHERE publisher_id IS NULL OR instrument_id IS NULL OR ts_recv IS NULL OR ts_event IS NULL')
    count('invalid candles',"SELECT count(*) FROM futures.candles WHERE alias IS NULL OR ts IS NULL OR publisher_id IS NULL OR instrument_id IS NULL OR open IS NULL OR high IS NULL OR low IS NULL OR close IS NULL OR volume IS NULL OR volume<0 OR high<greatest(open,close,low) OR low>least(open,close,high) OR open::text IN ('NaN','Infinity','-Infinity') OR high::text IN ('NaN','Infinity','-Infinity') OR low::text IN ('NaN','Infinity','-Infinity') OR close::text IN ('NaN','Infinity','-Infinity')")
    for t in ('contract_definitions','statistics_events'):
        rows=q(f'SELECT DISTINCT a.publisher_id,a.instrument_id FROM futures.candles a WHERE NOT EXISTS (SELECT 1 FROM futures.{t} b WHERE b.publisher_id=a.publisher_id AND b.instrument_id=a.instrument_id)'); add(t+' missing candle contracts','FAIL' if rows else 'PASS',rows)
    # Compare canonical UTC timestamps at full stored precision, avoiding PostgreSQL microsecond rounding.
    norm=lambda x: f"(replace(left({x},19),'T',' ') || '.' || rpad(coalesce(substring({x} from '[.]([0-9]+)'),''),9,'0'))"
    for t,col in [('candles','ts'),('contract_definitions','ts_recv'),('contract_definitions','ts_event'),('statistics_events','ts_recv'),('statistics_events','ts_event')]:
        count(t+'.'+col+' noncanonical UTC',f"SELECT count(*) FROM futures.{t} WHERE {col} IS NULL OR {col} !~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}[ T][0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}([.][0-9]{{1,9}})?(\\+00:00|Z)$'")
    if any(r['status']=='FAIL' and 'noncanonical' in r['check'] for r in out):
        add('PIT and lifecycle','WARN','Skipped: timestamp format not supported')
    else:
        first=f'SELECT alias,publisher_id,instrument_id,min({norm("ts")}) first_ts FROM futures.candles GROUP BY 1,2,3'
        for t in ('contract_definitions','statistics_events'):
            rows=q(f'WITH a AS ({first}) SELECT a.* FROM a WHERE NOT EXISTS (SELECT 1 FROM futures.{t} b WHERE b.publisher_id=a.publisher_id AND b.instrument_id=a.instrument_id AND {norm("b.ts_recv")}<=a.first_ts AND {norm("b.ts_event")}<=a.first_ts)'); add(t+' first candle PIT missing','FAIL' if rows else 'PASS',rows)
        rows=q(f'''WITH a AS ({first}) SELECT a.*,b.activation,b.expiration,b.min_price_increment,b.contract_multiplier FROM a LEFT JOIN LATERAL (SELECT * FROM futures.contract_definitions b WHERE b.publisher_id=a.publisher_id AND b.instrument_id=a.instrument_id AND {norm('b.ts_recv')}<=a.first_ts AND {norm('b.ts_event')}<=a.first_ts ORDER BY {norm('b.ts_recv')} DESC,{norm('b.ts_event')} DESC LIMIT 1) b ON true WHERE b.activation IS NULL OR b.expiration IS NULL OR {norm('b.activation')}>a.first_ts OR {norm('b.expiration')}<=a.first_ts OR b.min_price_increment IS NULL OR b.min_price_increment<=0 OR b.contract_multiplier IS NULL OR b.contract_multiplier<=0 OR b.min_price_increment::text IN ('NaN','Infinity','-Infinity') OR b.contract_multiplier::text IN ('NaN','Infinity','-Infinity') OR b.contract_multiplier=2147483647'''); add('first candle lifecycle/tick/multiplier exceptions','WARN' if rows else 'PASS',rows)
    types=q('SELECT stat_type,count(*) FROM futures.statistics_events GROUP BY 1 ORDER BY 1'); mapping={}
    try:
        from databento import StatType
        mapping={int(x.value):x.name for x in StatType}
    except (ImportError,TypeError,AttributeError):pass
    add('statistics enum mapping','PASS' if mapping and all(k in mapping for k,n in types) else 'WARN',[(k,mapping.get(k,'UNVERIFIED'),n) for k,n in types])
    for name in ('OPEN_INTEREST','SETTLEMENT_PRICE'):
        ids=[k for k,v in mapping.items() if v==name]
        if not ids:add(name,'WARN','Installed enum mapping unavailable');continue
        rows=q('SELECT publisher_id,instrument_id,count(*),count(DISTINCT left(ts_ref,10)),count(*) FILTER (WHERE '+('quantity' if name=='OPEN_INTEREST' else 'price')+' IS NULL) FROM futures.statistics_events WHERE stat_type=%s GROUP BY 1,2',(ids[0],));add(name+' coverage','INFO',rows)
        missing=q('SELECT DISTINCT a.publisher_id,a.instrument_id FROM futures.candles a WHERE NOT EXISTS (SELECT 1 FROM futures.statistics_events b WHERE b.publisher_id=a.publisher_id AND b.instrument_id=a.instrument_id AND b.stat_type=%s)',(ids[0],));add(name+' missing contracts','WARN' if missing else 'PASS',missing)
    count('nonfinite statistics prices',"SELECT count(*) FROM futures.statistics_events WHERE price::text IN ('NaN','Infinity','-Infinity')")
    add('statistics null payloads','INFO',q('SELECT stat_type,count(*) FILTER (WHERE price IS NULL),count(*) FILTER (WHERE quantity IS NULL),count(*) FILTER (WHERE ts_ref IS NULL) FROM futures.statistics_events GROUP BY 1 ORDER BY 1'))
    for t,col in [('candles','ts'),('statistics_events','ts_recv'),('contract_definitions','ts_recv')]:
        add(t+' monthly coverage','INFO',q(f'SELECT left({col},7),count(*),count(DISTINCT (publisher_id,instrument_id)) FROM futures.{t} GROUP BY 1 ORDER BY 1'))
    add('known degraded dates (partial list)','WARN',q('SELECT left(ts_recv,10),count(*) FROM futures.statistics_events WHERE left(ts_recv,10)=ANY(%s) GROUP BY 1 ORDER BY 1',(DEGRADED,)))
    for t,sql in [('candles',"SELECT * FROM futures.candles WHERE alias='ES.c.0' ORDER BY ts DESC LIMIT 1000"),('statistics', 'SELECT * FROM futures.statistics_events WHERE publisher_id=(SELECT publisher_id FROM futures.candles LIMIT 1) AND instrument_id=(SELECT instrument_id FROM futures.candles LIMIT 1) ORDER BY ts_recv DESC LIMIT 1000')]:
        start=time.perf_counter(); rows=q(sql);add(t+' query benchmark','INFO',{'rows':len(rows),'seconds':time.perf_counter()-start})
    add('revision preservation proof','WARN','Differing stored rows counted; source/cache reconciliation not performed. No proof of completeness.')
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--all',action='store_true');p.parse_args()
    from database.connection_pool import get_pool,close_pool
    out=[]
    try:
        with get_pool().connection() as c:
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            c.execute("SET LOCAL statement_timeout='15min'")
            out=audit(c)
    except Exception as e:
        out.append(dict(check='execution',status='FAIL',detail=type(e).__name__+': '+str(e)))
    finally:close_pool()
    folder=ROOT/'logs/validation';folder.mkdir(parents=True,exist_ok=True);base=folder/('metadata-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    base.with_suffix('.json').write_text(json.dumps(out,default=str,indent=2),encoding='utf-8')
    with base.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=['check','status','detail']);w.writeheader();w.writerows({**r,'detail':json.dumps(r['detail'],default=str)} for r in out)
    print('Reports:',base);return 1 if any(r['status']=='FAIL' for r in out) else 0
if __name__=='__main__':raise SystemExit(main())
