import argparse, time, logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from .options_config import SYMBOLS,DAYS,STRIKE_BAND,INTERVAL
from .alpaca_options_provider import Provider
from .option_chain import normalize,metrics
from .option_store import save

def age_seconds(stamp):
    try: return max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(stamp.replace('Z','+00:00'))).total_seconds())
    except (ValueError, TypeError, AttributeError): return None

def session_open():
    now=datetime.now(ZoneInfo('America/New_York'))
    return now.weekday()<5 and 570<=now.hour*60+now.minute<960

def collect(p,symbol):
    today=datetime.now(ZoneInfo('America/New_York')).date()
    start=(today+timedelta(days=1)).isoformat(); end=(today+timedelta(days=DAYS)).isoformat()
    spot,stamp=p.spot(symbol)
    contracts=list({c['symbol']:c for c in p.contracts(symbol,start,end)}.values())
    low,high=round(spot*(1-STRIKE_BAND),2),round(spot*(1+STRIKE_BAND),2)
    snaps=p.snapshots(symbol,start,end,low,high)
    rows=[normalize(c,snaps.get(c['symbol'],{}),spot) for c in contracts if low<=float(c['strike_price'])<=high]
    payload=dict(symbol=symbol,feed=p.feed,stock_feed=p.stock_feed,spot=spot,spot_timestamp=stamp,generated_at=datetime.now(timezone.utc).isoformat(),start=start,end=end,strike_range=[low,high],contracts=rows,expiry_metrics=metrics(contracts),status='RESEARCH_ONLY',snapshot_matches=sum(r['contract'] in snaps for r in rows))
    payload["spot_age_seconds"]=age_seconds(stamp)
    payload["market_session"]= "REGULAR_HOURS_WINDOW" if session_open() else "OUTSIDE_REGULAR_HOURS"
    payload["broadcast_eligible"]=False
    save(payload)
    logging.info('%s | contracts=%d | matched=%d | Greeks=%d',symbol,len(rows),payload['snapshot_matches'],sum(r['delta'] is not None for r in rows))

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--symbols',nargs='+',default=SYMBOLS,choices=SYMBOLS); parser.add_argument('--once',action='store_true'); parser.add_argument('--allow-after-hours',action='store_true'); args=parser.parse_args()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s | %(levelname)s | %(message)s'); p=Provider()
    while True:
        if not args.once and not args.allow_after_hours and not session_open():
            logging.info("Outside regular weekday hours; waiting 60 seconds")
            time.sleep(60); continue
        failed=False
        for symbol in args.symbols:
            if not args.once and not args.allow_after_hours and not session_open(): break
            try: collect(p,symbol)
            except Exception as e: logging.error('%s: %s',symbol,e); failed=True
        if args.once: return int(failed)
        time.sleep(INTERVAL)
if __name__=='__main__': raise SystemExit(main())
