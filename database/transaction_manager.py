from contextlib import contextmanager
from .connection_pool import get_pool
@contextmanager
def transaction(read_only=True):
    with get_pool().connection() as conn:
        with conn.transaction():
            if read_only:
                conn.execute('SET TRANSACTION READ ONLY')
            yield conn
