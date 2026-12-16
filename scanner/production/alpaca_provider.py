import os, requests, pandas as pd
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from config.settings import RAW_DIR
from database.db import connect, initialize
load_dotenv()
class AlpacaProvider:
    def __init__(self):
        self.key=os.getenv("ALPACA_API_KEY",""); self.secret=os.getenv("ALPACA_SECRET_KEY","")
        if not self.key or not self.secret: raise RuntimeError("Set ALPACA_API_KEY and ALPACA_SECRET_KEY in .env")
        self.data_url=os.getenv("ALPACA_DATA_URL","https://data.alpaca.markets").rstrip("/")
        self.trading_url=os.getenv("ALPACA_TRADING_URL","https://paper-api.alpaca.markets").rstrip("/")
        self.feed=os.getenv("ALPACA_FEED","iex")
        self.headers={"APCA-API-KEY-ID":self.key,"APCA-API-SECRET-KEY":self.secret}
    def _get(self,url,params=None):
        r=requests.get(url,headers=self.headers,params=params,timeout=45)
        if r.status_code>=400: raise RuntimeError(f"Alpaca HTTP {r.status_code}: {r.text[:500]}")
        return r.json()
    def download_bars(self,symbol,timeframe,months=6):
        now=datetime.now(timezone.utc); start=now-timedelta(days=30*months)
        url=f"{self.data_url}/v2/stocks/{symbol}/bars"
        tf_map={"5m":"5Min","15m":"15Min","30m":"30Min","1h":"1Hour","1d":"1Day","1w":"1Week"}
        if timeframe not in tf_map: raise ValueError(f"Unsupported timeframe: {timeframe}")
        params={"timeframe":tf_map[timeframe],"start":start.isoformat(),"end":now.isoformat(),
                "limit":10000,"adjustment":"raw","feed":self.feed}
        rows=[]; token=None
        while True:
            if token: params["page_token"]=token
            data=self._get(url,params)
            rows.extend(data.get("bars",[])); token=data.get("next_page_token")
            if not token: break
        if not rows: raise RuntimeError("Provider returned no bars (check feed, entitlement, symbol and timeframe).")
        df=pd.DataFrame(rows).rename(columns={"t":"timestamp","o":"open","h":"high","l":"low","c":"close","v":"volume","n":"trade_count","vw":"vwap"})
        df["timestamp"]=pd.to_datetime(df["timestamp"],utc=True)
        RAW_DIR.mkdir(parents=True,exist_ok=True); path=RAW_DIR/f"{symbol}_{timeframe}.csv"
        df.to_csv(path,index=False)
        initialize()
        with connect() as con:
            con.execute("INSERT OR IGNORE INTO securities(symbol) VALUES(?)",(symbol,))
            sid=con.execute("SELECT security_id FROM securities WHERE symbol=?",(symbol,)).fetchone()[0]
            con.execute("INSERT INTO data_download_history(security_id,provider,timeframe,start_date,end_date,candle_count,status,file_path) VALUES(?,?,?,?,?,?,?,?)",
                (sid,"ALPACA",timeframe,start.isoformat(),now.isoformat(),len(df),"SUCCESS",str(path)))
            con.execute("""INSERT INTO provider_data_status(security_id,provider,timeframe,available_from,available_to,status,last_error)
                VALUES(?,?,?,?,?,'AVAILABLE',NULL) ON CONFLICT(security_id,provider,timeframe) DO UPDATE SET
                available_from=excluded.available_from,available_to=excluded.available_to,last_checked=CURRENT_TIMESTAMP,status='AVAILABLE',last_error=NULL""",
                (sid,"ALPACA",timeframe,df.timestamp.min().isoformat(),df.timestamp.max().isoformat()))
        return path,len(df)

    def sync_us_equity_universe(self):
        """Import Alpaca-supported active US-equity assets; does not auto-add them to the scan watchlist."""
        assets=self._get(self.trading_url+"/v2/assets",{"status":"active","asset_class":"us_equity"})
        if not isinstance(assets,list):
            raise RuntimeError("Unexpected asset-universe response; refusing to modify the securities master.")
        initialize()
        imported=0
        with connect() as con:
            for a in assets:
                symbol=(a.get("symbol") or "").strip().upper()
                if not symbol: continue
                con.execute("""INSERT INTO securities(symbol,company_name,exchange,security_type,is_active,last_updated)
                    VALUES(?,?,?,?,1,CURRENT_TIMESTAMP)
                    ON CONFLICT(symbol) DO UPDATE SET company_name=excluded.company_name,
                    exchange=excluded.exchange,security_type=excluded.security_type,is_active=1,last_updated=CURRENT_TIMESTAMP""",
                    (symbol,a.get("name"),a.get("exchange"),a.get("class") or "US_EQUITY"))
                sid=con.execute("SELECT security_id FROM securities WHERE symbol=?",(symbol,)).fetchone()[0]
                con.execute("""INSERT INTO provider_security_mappings(security_id,provider,provider_symbol,provider_asset_id,status)
                    VALUES(?,?,?,?,?) ON CONFLICT(provider,provider_symbol) DO UPDATE SET
                    security_id=excluded.security_id,provider_asset_id=excluded.provider_asset_id,
                    status=excluded.status,last_verified=CURRENT_TIMESTAMP""",
                    (sid,"ALPACA",symbol,a.get("id"),a.get("status")))
                imported+=1
        return imported
