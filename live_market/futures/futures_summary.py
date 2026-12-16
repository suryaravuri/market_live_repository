import argparse,json,os,tempfile,sqlite3
from pathlib import Path
import pandas as pd
from .futures_scanner import scan
from .futures_heatmap import heatmap
from .futures_commentary import commentary, grouped_rankings
from .futures_alerts import collect_alerts

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
        tmp=f.name
        try: json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)
        except Exception:
            f.close(); os.unlink(tmp); raise
    os.replace(tmp,path)

def build(db,as_of):
    rows,missing=scan(db,as_of)
    dates=[r['report_date'] for r in rows if r['report_date'] and r['settlement_change_pct'] is not None]
    date=max(dates,default=None)
    ranked=sorted([r for r in rows if date and r['report_date']==date and r['settlement_change_pct'] is not None],key=lambda r:abs(r['settlement_change_pct']),reverse=True)
    return dict(strategy_setups=[dict(symbol=r['symbol'],contract=r['contract'],**setup) for r in rows for setup in r['strategy_setups']],trade_setups=sorted([dict(symbol=r['symbol'],contract=r['contract'],**r['trade_setup']) for r in rows],key=lambda r:abs(r['score']),reverse=True),market='US futures',mode='HISTORICAL_RESEARCH',broadcast_eligible=False,generated_at=as_of.isoformat(),ranking_report_date=date,instruments=rows,unavailable=missing,ranked_movements=ranked,heatmap=heatmap(rows),alerts=collect_alerts(rows,as_of),grouped_movements=grouped_rankings(ranked))

def save_history(path, setups):
    path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE IF NOT EXISTS signals(symbol TEXT, contract TEXT, signal_time TEXT, version TEXT, payload TEXT, PRIMARY KEY(symbol,contract,signal_time,version))')
        for r in setups:
            if r.get('signal_time') and r.get('contract'):
                c.execute('INSERT OR IGNORE INTO signals VALUES(?,?,?,?,?)',(r['symbol'],r['contract'],r['signal_time'],r['version'],json.dumps(r,allow_nan=False)))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',default='data/live/futures/futures.db'); p.add_argument('--output',default='data/live/futures/intelligence'); a=p.parse_args()
    s=build(a.db,pd.Timestamp.now(tz='UTC')); out=Path(a.output)
    save_history(out/'signal_history.db',s['strategy_setups'])
    write(out/'futures_summary_latest.json',s); write(out/'futures_commentary_latest.json',dict(mode=s['mode'],broadcast_eligible=False,generated_at=s['generated_at'],**commentary(s)))
    print(f'Scanned {len(s["instruments"])}/16 instruments; unavailable: {s["unavailable"]}'); print('Historical research outputs:',out)
if __name__=='__main__': main()
