"""Read-only repository; cursor lifetime belongs to caller transaction."""
from databento_dbn import StatType, StatUpdateAction

def dictionaries(cursor):
    names=[d.name for d in cursor.description]
    for row in cursor:yield dict(zip(names,row))

def metadata(conn,p,i):
    defs=list(dictionaries(conn.execute('SELECT * FROM futures.contract_definitions WHERE publisher_id=%s AND instrument_id=%s',(p,i))))
    rows=list(dictionaries(conn.execute('SELECT ts_recv,ts_event,ts_ref,sequence,stat_type,update_action,price,quantity FROM futures.statistics_events WHERE publisher_id=%s AND instrument_id=%s AND stat_type IN (3,9)',(p,i))))
    for r in rows:
        r['kind']=StatType(r['stat_type']).name; r['action']=StatUpdateAction(r['update_action']).name; r['value']=r['quantity'] if r['kind']=='OPEN_INTEREST' else r['price']
    return defs,rows

def candles(conn,alias,start,end):
    # Normalize stored UTC text before filtering; no precision-losing SQL timestamp cast.
    norm="replace(left(ts,19),'T',' ') || '.' || rpad(coalesce(substring(ts from '[.]([0-9]+)'),''),9,'0')"
    with conn.cursor(name='historical_bars') as cur:
        cur.itersize=5000
        cur.execute(f'SELECT alias,ts,publisher_id,instrument_id,open,high,low,close,volume FROM futures.candles WHERE alias=%s AND ({norm}) >= %s AND ({norm}) < %s ORDER BY ({norm}),publisher_id,instrument_id',(alias,start,end))
        yield from dictionaries(cur)
