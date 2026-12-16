import unittest,tempfile,sqlite3
from pathlib import Path
from .audit import *
from .pipeline import sqlite_open,cache_compare

def row(**kw):
    r=dict(alias='ES.c.0',ts='2025-12-01T00:00:00Z',publisher_id=1,instrument_id=2,open=10,high=11,low=9,close=10,volume=3);r.update(kw);return r
class Tests(unittest.TestCase):
    def test_normalization(self):self.assertEqual(index([row()]),index([row(ts='2025-11-30T18:00:00-06:00')]))
    def test_modified(self):self.assertEqual(compare(index([row()]),index([row(volume=4)]))['counts'],{'modified':1})
    def test_missing_extra(self):self.assertEqual(compare(index([row()]),index([row(instrument_id=3)]))['counts'],{'missing_right':1,'extra_right':1})
    def test_duplicate(self):
        with self.assertRaises(ValueError):index([row(),row()])
    def test_fraction(self):
        with self.assertRaises(ValueError):index([row(ts='2025-12-01T00:00:00.000000001Z')])
    def test_hash(self):
        a,b=row(),row(ts='2025-12-01T00:01:00Z');self.assertEqual(fingerprint(index([a,b])),fingerprint(index([b,a])))
    def test_readonly(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.db';c=sqlite3.connect(p);c.execute('create table t(x)');c.commit();c.close();c=sqlite_open(p)
            try:
                with self.assertRaises(sqlite3.OperationalError):c.execute('insert into t values (1)')
            finally:c.close()
    def test_empty_registry(self):self.assertFalse(registry_status([],0,0)['closure_certification_ready'])
    def test_cache_absent(self):self.assertFalse(cache_compare([], 'ES.c.0',{},print)['vendor_completeness'])
if __name__=='__main__':unittest.main()
