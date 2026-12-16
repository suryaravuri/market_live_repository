from pathlib import Path
from dotenv import dotenv_values
ROOT = Path(__file__).resolve().parent.parent
SQLITE = ROOT / 'data/live/futures/futures.db'
def settings():
    c = dotenv_values(ROOT / '.env')
    return dict(host=c['POSTGRES_HOST'], port=int(c['POSTGRES_PORT']), dbname=c['POSTGRES_DB'], user=c['POSTGRES_USER'], password=c['POSTGRES_PASSWORD'], connect_timeout=10)
