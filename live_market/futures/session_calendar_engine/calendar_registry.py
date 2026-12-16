import json
from pathlib import Path
from functools import lru_cache
@lru_cache(maxsize=1)
def load():
    return tuple(json.loads(Path(__file__).with_name(n).read_text()) for n in ('exchange_sessions.json','exchange_holidays.json'))
