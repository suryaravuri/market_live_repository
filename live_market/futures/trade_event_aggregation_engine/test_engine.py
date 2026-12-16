import unittest,tempfile
from pathlib import Path
import pandas as pd
from .audit import audit,buckets
from .pipeline import atomic,verify,digest

def rows():
    return [dict(alias='ES.c.0',ts=t.isoformat(),publisher_id=1,instrument_id=2,open=100.,high=101.,low=99.,close=100.,volume=1) for i,t in enumerate(pd.date_range('2026-02-03T15:00Z',periods=65,freq='min')) if i!=2]
class Tests(unittest.TestCase):
    def test_sparse(self):
        r=audit(rows(),'ES.c.0',lambda x:None,100);c=r['counts'];self.assertGreater(c['5/observed_event/rows'],c['5/strict/rows']);self.assertEqual(r['financial_backtest'],'BLOCKED')
    def test_deterministic(self):
        a=audit(rows(),'ES.c.0',lambda x:None);b=audit(rows(),'ES.c.0',lambda x:None);self.assertEqual(a,b)
    def test_duplicate(self):
        with self.assertRaises(ValueError):audit(rows()+rows()[:1],'ES.c.0',lambda x:None)
    def test_boundary(self):
        r=rows();r[2]['instrument_id']=3;out=audit(r,'ES.c.0',lambda x:None);self.assertEqual(out['counts']['segments'],3)
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);a='ES.c.0';atomic(p/(a+'.json'),dict(alias=a,config={}));(p/(a+'.jsonl.gz')).write_bytes(b'x');atomic(p/(a+'.checkpoint.json'),dict(report=digest(p/(a+'.json')),events=digest(p/(a+'.jsonl.gz'))));self.assertIsNotNone(verify(p,a,{}));(p/(a+'.jsonl.gz')).write_bytes(b'y')
            with self.assertRaises(ValueError):verify(p,a,{})
if __name__=='__main__':unittest.main()
