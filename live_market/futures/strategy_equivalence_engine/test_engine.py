import unittest
import pandas as pd
from .replay import frames,prepare,checkpoint,restore,audit
from ..unified_indicator_engine.validation import vectors
class Tests(unittest.TestCase):
    def rows(self):return [dict(r,eligible=True) for r in vectors('oscillating')]
    def test_completed(self):
        r=self.rows();self.assertEqual(len(frames(r[:59],60)),0);self.assertEqual(len(frames(r[:60],60)),1);self.assertEqual(len(frames(r[:30]+r[31:60],60)),0)
    def test_prefix(self):
        r=self.rows();a=prepare(r[:120]);b=prepare(r)
        for p in a:
            for m in a[p]:

                x = a[p][m].copy()
                y = b[p][m].iloc[:len(x)].copy()

                # Verify indicator readiness independently.
                pd.testing.assert_frame_equal(
                    x.isna(),
                    y.isna()
                )

                # Normalize missing-value representations.
                x = x.astype(object).where(x.notna(), None)
                y = y.astype(object).where(y.notna(), None)

                # Preserve strict numerical comparison.
                pd.testing.assert_frame_equal(
                    x,
                    y,
                    check_dtype=False,
                    check_exact=False,
                    atol=1e-8,
                    rtol=0
                )
    def test_recovery(self):
        r=self.rows();self.assertEqual(restore(checkpoint(r)),r);c=checkpoint(r);c['payload']+=' ';self.assertRaises(ValueError,restore,c)
    def test_audit(self):
        r=self.rows();c=audit(r,'TEST',0,.25,50,{},lambda x:None,100);self.assertEqual(c['eligible'],420);self.assertGreaterEqual(c['evaluated'],5)
if __name__=='__main__':unittest.main()
