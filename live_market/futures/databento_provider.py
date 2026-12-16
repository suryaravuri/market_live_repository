import os
from dotenv import load_dotenv
from .futures_config import DATASET, CONTINUOUS_SYMBOLS, SCHEMA

def fetch(start, end, max_cost):
    import databento as db
    load_dotenv(override=True)
    key = os.getenv('DATABENTO_API_KEY')
    if not key: raise RuntimeError('Missing Databento API key')
    client = db.Historical(key=key)
    params = dict(dataset=DATASET, symbols=CONTINUOUS_SYMBOLS, stype_in='continuous', schema=SCHEMA, start=start, end=end)
    cost = float(client.metadata.get_cost(**params))
    print(f'Estimated cost: ${cost:.6f}', flush=True)
    if not 0 <= cost <= max_cost: raise RuntimeError('Cost guard rejected request')
    return client.timeseries.get_range(**params).to_df()
