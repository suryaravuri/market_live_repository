from threading import Lock
from psycopg_pool import ConnectionPool
from .config import settings
_lock = Lock()
_pool = None
def get_pool():
    global _pool
    with _lock:
        if _pool is None:
            p = ConnectionPool(kwargs=settings(), min_size=2, max_size=10, timeout=30, max_idle=300, max_lifetime=1800, check=ConnectionPool.check_connection, open=False)
            try:
                p.open(wait=True, timeout=30)
            except Exception:
                p.close(); raise
            _pool = p
        return _pool
def close_pool():
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close(); _pool = None
