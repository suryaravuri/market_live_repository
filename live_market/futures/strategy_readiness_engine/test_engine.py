import unittest
from .audit import qualified,audit,Cache,v1,views_at
from ..unified_indicator_engine.validation import vectors
class Tests(unittest.TestCase):
    def rows(self):return [dict(r,eligible=i>=199) for i,r in enumerate(vectors('oscillating'))]
    def test_qualified(self):
        r=dict(signal='BUY',coverage=100,entry=10,stop=9,target1=11,target=12,target3=13,risk_per_contract=50,actionable=False)
        self.assertTrue(qualified(r));self.assertFalse(qualified(dict(r,stop=11)))
    def test_prefix(self):
        import pandas as pd
        r=self.rows();cut=pd.Timestamp(r[119]['ts'])+pd.Timedelta(minutes=1)
        a=views_at(v1.prepare(r[:120]),cut);b=views_at(v1.prepare(r),cut)
        for p in a:
            for m in a[p]:
                x,y=a[p][m],b[p][m];pd.testing.assert_frame_equal(x.isna(),y.isna());pd.testing.assert_frame_equal(x.astype(object).where(x.notna(),None),y.astype(object).where(y.notna(),None),check_dtype=False,check_exact=False,atol=1e-8,rtol=0)
    def test_counts(self):
        r=self.rows();c=audit(r,'TEST',0,.25,50,{},lambda x:None,100,Cache(),1000)
        self.assertEqual(c['eligible'],sum(x['eligible'] for x in r));self.assertGreater(c['evaluated'],0);self.assertEqual(c['evaluated'],c['pandas/breakout/evaluated']);self.assertEqual(c['pandas/breakout/actionable'],0)
    def test_duplicate(self):
        r=self.rows();r.insert(1,r[0]);self.assertRaises(ValueError,audit,r,'TEST',0,.25,50,{},lambda x:None,100,Cache(),0)
