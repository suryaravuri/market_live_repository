import unittest
from collections import Counter
import pandas as pd
from .audit import classify,recalculate,registry,v1,audit,Cache

def rows(n=65,start='2026-02-03T14:00:00Z'):
    return [dict(ts=t.isoformat(),session='2026-02-03',publisher_id=1,instrument_id=2,open=100+i/10,high=101+i/10,low=99+i/10,close=100+i/10,volume=10,eligible=True) for i,t in enumerate(pd.date_range(start,periods=n,freq='min'))]
class Tests(unittest.TestCase):
    def test_registry(self):self.assertFalse(registry()['historical_verified'])
    def test_closure(self):
        a=pd.Timestamp('2026-02-03T22:00Z');b=a+pd.Timedelta(hours=1)
        self.assertEqual(classify('ES',a,b,set())[0],'PROVISIONAL_CLOSURE')
    def test_open(self):
        a=pd.Timestamp('2026-02-03T14:00Z');self.assertEqual(classify('ES',a,a+pd.Timedelta(minutes=1),set())[0],'UNRESOLVED_OPEN_GAP')
    def test_recalculation(self):
        r=rows(110);del r[55];b=v1.frames(r,1);c=Counter();d=recalculate(b,'ES',1,set(b.ts),c,lambda x:None)
        self.assertEqual(d['retain'].ema50.notna().sum(),60);self.assertEqual(d['reset'].ema50.notna().sum(),11)
        pd.testing.assert_frame_equal(d['reset'],d['evidence'])
    def test_rollover(self):
        r=rows(100);r[50]['instrument_id']=3
        for x in r[51:]:x['instrument_id']=3
        b=v1.frames(r,1);d=recalculate(b,'ES',1,set(b.ts),Counter(),lambda x:None)
        for f in d.values():self.assertTrue(pd.isna(f.iloc[50].ema50))
    def test_prefix(self):
        r=rows(120);b=v1.frames(r,5);a=recalculate(b,'ES',5,set(pd.to_datetime([x['ts'] for x in r])),Counter(),lambda x:None)
        r=r[:80];b=v1.frames(r,5);d=recalculate(b,'ES',5,set(pd.to_datetime([x['ts'] for x in r])),Counter(),lambda x:None)
        for p in d:pd.testing.assert_frame_equal(a[p].iloc[:len(d[p])].reset_index(drop=True),d[p])
    def test_audit(self):
        c=audit(rows(), 'ES.c.0',0,.25,50,{},lambda x:None,100,Cache(),1000);self.assertEqual(c['eligible'],65);self.assertEqual(c['strategy_sampled'],1)
if __name__=='__main__':unittest.main()
