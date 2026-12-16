from time import perf_counter
from .repositories.candle_repository import CandleRepository
def benchmark():
    for i in range(3):
        start=perf_counter(); rows=CandleRepository().latest('ES.c.0'); print(f'Latest candles: {len(rows)} rows, {perf_counter()-start:.6f}s')
