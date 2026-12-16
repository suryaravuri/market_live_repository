from .calendar_registry import load
def holiday(day):
    return next((x for x in load()[1]['windows'] if x['start']<=day.isoformat()<=x['end']),None)
