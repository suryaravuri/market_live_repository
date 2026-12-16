from datetime import datetime,timezone
from zoneinfo import ZoneInfo
CT=ZoneInfo('America/Chicago')
def utc(value):
    if isinstance(value,str): value=datetime.fromisoformat(value.replace('Z','+00:00'))
    if value.tzinfo is None: raise ValueError('Timezone required')
    return value.astimezone(timezone.utc)
