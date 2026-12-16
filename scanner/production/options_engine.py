import os, requests, pandas as pd
from datetime import date, timedelta
from dotenv import load_dotenv
from database.db import connect, initialize
load_dotenv()
class AlpacaOptions:
    def __init__(self):
        self.key=os.getenv("ALPACA_API_KEY",""); self.secret=os.getenv("ALPACA_SECRET_KEY","")
        if not self.key or not self.secret: raise RuntimeError("Set Alpaca credentials in .env")
        self.trading=os.getenv("ALPACA_TRADING_URL","https://paper-api.alpaca.markets").rstrip("/")
        self.data=os.getenv("ALPACA_DATA_URL","https://data.alpaca.markets").rstrip("/")
        self.feed=os.getenv("ALPACA_OPTIONS_FEED","indicative")
        self.headers={"APCA-API-KEY-ID":self.key,"APCA-API-SECRET-KEY":self.secret}
    def get(self,url,params):
        r=requests.get(url,headers=self.headers,params=params,timeout=45)
        if r.status_code>=400: raise RuntimeError(f"Alpaca options HTTP {r.status_code}: {r.text[:400]}")
        return r.json()
    def analyze(self,symbol,underlying_price,direction,security_id,run_id=None):
        today=date.today(); exp_min=(today+timedelta(days=7)).isoformat(); exp_max=(today+timedelta(days=45)).isoformat()
        contracts=self.get(self.trading+"/v2/options/contracts",{"underlying_symbols":symbol,"status":"active",
            "expiration_date_gte":exp_min,"expiration_date_lte":exp_max,"limit":10000}).get("option_contracts",[])
        option_type="call" if direction=="UP" else "put"
        contracts=[c for c in contracts if c.get("type")==option_type and c.get("tradable")]
        if not contracts: return []
        # Restrict strikes to a practical band around spot before snapshot calls.
        contracts=[c for c in contracts if 0.85*underlying_price <= float(c.get("strike_price",0)) <= 1.15*underlying_price]
        snapshots={}
        for offset in range(0,len(contracts),100):
            symbols=",".join(c["symbol"] for c in contracts[offset:offset+100])
            snap=self.get(self.data+"/v1beta1/options/snapshots",{"symbols":symbols,"feed":self.feed}).get("snapshots",{})
            snapshots.update(snap)
        rows=[]
        for c in contracts:
            s=snapshots.get(c["symbol"],{}); q=s.get("latestQuote",{}); t=s.get("latestTrade",{})
            bid=float(q.get("bp") or 0); ask=float(q.get("ap") or 0)
            if bid<=0 or ask<=0 or ask<bid: continue
            mid=(bid+ask)/2; spread=(ask-bid)/mid if mid else 9
            if spread>0.25: continue
            greeks=s.get("greeks",{})
            iv=s.get("impliedVolatility")
            row={"symbol":symbol,"direction":direction,"expiration":c.get("expiration_date"),"strike":float(c["strike_price"]),
                 "option_symbol":c["symbol"],"bid":bid,"ask":ask,"mid":mid,"spread_pct":spread,
                 "last":float(t.get("p") or 0),"volume":None,"open_interest":int(c.get("open_interest") or 0),
                 "iv":float(iv) if iv is not None else None,"delta":greeks.get("delta"),"gamma":greeks.get("gamma"),
                 "theta":greeks.get("theta"),"vega":greeks.get("vega"),"breakeven":float(c["strike_price"])+mid if option_type=="call" else float(c["strike_price"])-mid,
                 "max_loss":round(mid*100,2),"max_profit":None,"provider":"ALPACA","feed":self.feed,
                 "quote_timestamp":q.get("t")}
            # Liquidity/price sanity score for ranking only, not expected return.
            row["liquidity_score"]=round(min(1, (row["open_interest"] or 0)/500) * max(0,1-spread),4)
            rows.append(row)
        rows=sorted(rows,key=lambda x:x["liquidity_score"],reverse=True)[:10]
        initialize()
        with connect() as con:
            for r in rows:
                cur=con.execute("""INSERT INTO options_analysis_history(run_id,security_id,provider,strategy_type,underlying_price,expiration,strike,option_symbol,bid,ask,last,volume,open_interest,implied_volatility,delta,gamma,theta,vega,breakeven,max_profit,max_loss,risk_reward,quote_timestamp,analysis_status)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (run_id,security_id,"ALPACA",option_type.upper(),underlying_price,r["expiration"],r["strike"],r["option_symbol"],r["bid"],r["ask"],r["last"],r["volume"],r["open_interest"],r["iv"],r["delta"],r["gamma"],r["theta"],r["vega"],r["breakeven"],None,r["max_loss"],None,r["quote_timestamp"],"CANDIDATE_RESEARCH_ONLY"))
                con.execute("INSERT INTO options_analysis_latest(security_id,strategy_type,analysis_id) VALUES(?,?,?) ON CONFLICT(security_id,strategy_type) DO UPDATE SET analysis_id=excluded.analysis_id,updated_at=CURRENT_TIMESTAMP",(security_id,option_type.upper(),cur.lastrowid))
        return rows
