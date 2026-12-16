import unittest, tempfile, sqlite3
from pathlib import Path
from unittest.mock import patch
from database.sqlite_provider import SQLiteProvider
class TestSQLite(unittest.TestCase):
    def test_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.db'
            with sqlite3.connect(p) as c: c.execute('CREATE TABLE t (id int)')
            c.close()
            with patch('database.sqlite_provider.SQLITE',p):
                self.assertEqual(SQLiteProvider().fetch('SELECT count(*) FROM t'),[(0,)])
                with self.assertRaises(sqlite3.OperationalError): SQLiteProvider().fetch('INSERT INTO t VALUES (1)')
