import sqlite3
from contextlib import closing
from .config import SQLITE
class SQLiteProvider:
    def fetch(self, query, params=()):
        with closing(sqlite3.connect(SQLITE.as_uri()+'?mode=ro', uri=True)) as conn:
            conn.execute('PRAGMA query_only=ON')
            return conn.execute(query, params).fetchall()
