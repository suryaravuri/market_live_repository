"""Known degraded UTC dates; session calendar deliberately unverified."""
DEGRADED=set('2025-11-28 2026-01-31 2026-03-15 2026-03-16 2026-03-21 2026-04-10 2026-05-24 2026-11-01 2026-11-08 2026-11-15'.split())
def quality(ts):
    return {'known_degraded':ts[:10] in DEGRADED,'session_status':'UNVERIFIED','calendar_verified':False}
