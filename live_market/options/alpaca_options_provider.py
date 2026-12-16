import os, time
import requests
from dotenv import load_dotenv

class Provider:
    def __init__(self):
        load_dotenv('.env', override=True)
        self.feed = os.getenv('ALPACA_OPTIONS_FEED','indicative')
        self.stock_feed = os.getenv('ALPACA_FEED','iex')
        self.data = os.getenv('ALPACA_DATA_URL','https://data.alpaca.markets').rstrip('/')
        self.trading = os.getenv('ALPACA_TRADING_URL','https://paper-api.alpaca.markets').rstrip('/')
        self.session = requests.Session()
        self.contract_cache = {}
        headers = {'APCA-API-KEY-ID':os.getenv('ALPACA_API_KEY'), 'APCA-API-SECRET-KEY':os.getenv('ALPACA_SECRET_KEY')}
        if not all(headers.values()): raise RuntimeError('Missing Alpaca credentials')
        self.session.headers.update(headers)
    def get(self,url,params):
        for attempt in range(4):
            time.sleep(.4)
            r = self.session.get(url,params=params,timeout=45)
            if r.status_code in (429,500,502,503,504) and attempt<3:
                time.sleep(15 * (attempt+1)); continue
            r.raise_for_status(); return r.json()
    def pages(self,url,params,key):
        params=dict(params); seen=set()
        while True:
            data=self.get(url,params)
            yield data.get(key) or ({} if key=='snapshots' else [])
            token=data.get('next_page_token')
            if not token: break
            if token in seen: raise RuntimeError('Repeated pagination token')
            seen.add(token); params['page_token']=token
    def spot(self,symbol):
        data=self.get(f'{self.data}/v2/stocks/{symbol}/snapshot',{'feed':self.stock_feed})
        trade=data.get('latestTrade') or {}
        if not trade.get('p'): raise RuntimeError('Underlying price unavailable')
        return float(trade['p']),trade.get('t')
    def contracts(self,symbol,start,end):
        key=(symbol,start,end)
        cached=self.contract_cache.get(key)
        if cached and time.monotonic()-cached[0]<900:
            yield from cached[1]; return
        rows=[]
        for page in self.pages(self.trading+'/v2/options/contracts',{'underlying_symbols':symbol,'status':'active','expiration_date_gte':start,'expiration_date_lte':end,'limit':1000},'option_contracts'):
            rows.extend(page)
        self.contract_cache[key]=(time.monotonic(),rows)
        yield from rows
    def snapshots(self,symbol,start,end,low,high):
        result={}
        for page in self.pages(f'{self.data}/v1beta1/options/snapshots/{symbol}',{'feed':self.feed,'expiration_date_gte':start,'expiration_date_lte':end,'strike_price_gte':low,'strike_price_lte':high,'limit':1000},'snapshots'):
            result.update(page)
        return result
