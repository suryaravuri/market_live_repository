import unittest,math
from .precision import stable,decimal_reference
from .engine import Engine
from .pipeline import audit
from ..unified_indicator_engine.validation import vectors
class Tests(unittest.TestCase):
    def test_precision(self):
        for base in (100,40000,1e8):
            x=[base+math.sin(i)*.01 for i in range(20)]
            self.assertLessEqual(max(abs(a-b) for a,b in zip(stable(x),decimal_reference(x))),math.ulp(base))
    def test_recovery(self):
        e=Engine();rows=list(vectors('oscillating'))
        for b in rows[:210]:e.update(b,session='test')
        f=Engine.restore(e.checkpoint());self.assertEqual(e.update(rows[210],session='test'),f.update(rows[210],session='test'))
    def test_reference(self):
        rows=list(vectors('oscillating'));m,_=audit(rows,'test',0,.25,lambda x:None)
        self.assertEqual(len(m),38);self.assertFalse(any(v['mismatches'] or v['readiness_mismatch'] for v in m.values()))
    def test_reset(self):
        e=Engine();rows=list(vectors('rising'))
        for b in rows[:210]:e.update(b,session='test')
        self.assertIsNone(e.update(rows[210],session='test',resets=['OPEN_GAP'])['ema200'])
