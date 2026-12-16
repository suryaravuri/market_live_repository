import unittest
from collections import Counter
from .audit import *
from ..production_aggregation_engine.test_engine import Tests as PreviousTests
class ContractTests(unittest.TestCase):
    def test_audit(self):
        rows=PreviousTests().rows('gap');events=[]
        c=audit(rows,'ES.c.0',3,.25,50,{},events.append,100,Cache(),1000)
        self.assertEqual(c['eligible'],221)
        for m in v1.FRAMES:
            k=f'frame/{m}/';self.assertEqual(c[k+'strict'],c[k+'evidence_aware']);self.assertGreaterEqual(c[k+'retain_ema50_ready_rows'],c[k+'reset_ema50_ready_rows'])
    def test_sequence(self):
        d=PreviousTests().raw(PreviousTests().rows()[:10]);a=completed(d,5,d.ts.iloc[-1]+pd.Timedelta(minutes=1));c=Counter();compare_sequences(a,a,5,c,lambda x:self.fail(str(x)));self.assertEqual(c['shared'],2);self.assertEqual(c['different'],0)
if __name__=='__main__':unittest.main()
