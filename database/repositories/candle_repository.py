from ..postgres_provider import PostgresProvider
class CandleRepository:
    def __init__(self, provider=None): self.provider = provider or PostgresProvider()
    def latest(self, alias, limit=1000):
        if not 1 <= limit <= 100000: raise ValueError('Invalid limit')
        return self.provider.fetch('SELECT alias,ts,publisher_id,instrument_id,open,high,low,close,volume FROM futures.candles WHERE alias=%s ORDER BY ts DESC,publisher_id,instrument_id LIMIT %s',(alias,limit))
