import unittest,json
from pathlib import Path
from .indicators import Indicators
from .gap_evidence import classify
from .evidence import gates,registry
class Tests(unittest.TestCase):
    def test_flat(self):
        i=Indicators()
        for _ in range(200):v=i.update(101,99,100)
        self.assertEqual((v['ema'][200],v['rsi'],v['atr'],v['macd'],v['signal']),(100,50,2,0,0))
    def test_rising(self):
        i=Indicators()
        for x in range(1,201):v=i.update(x+1,x-1,x)
        self.assertAlmostEqual(v['macd'],7);self.assertEqual(v['rsi'],100);self.assertEqual(v['atr'],2)
    def test_reset(self):
        i=Indicators()
        for _ in range(200):i.update(101,99,100)
        self.assertIsNone(Indicators().update(201,199,200)['ema'][200])
    def test_gap_preserve(self):
        i=Indicators();j=Indicators()
        for x in range(200):self.assertEqual(i.update(x+1,x-1,x),j.update(x+1,x-1,x))
        self.assertTrue(classify({'PROVISIONAL_OPEN':1},[],3)['effective_preservation'])
        self.assertEqual(i.update(205,203,204),j.update(205,203,204))
    def test_mixed(self):
        d=classify({'PROVISIONAL_OPEN':1,'UNKNOWN_SCHEDULE':1747,'PROVISIONAL_CLOSED':1440},['UNKNOWN_GAP'],3)
        self.assertEqual(d['elapsed'],3188);self.assertTrue(d['overridden']);self.assertFalse(d['effective_preservation'])
    def test_gate(self):self.assertFalse(all(gates(True,True).values()))
    def test_registry(self):self.assertEqual(len(registry()),16);self.assertTrue(all(not x['historical_certified'] for x in registry().values()))
    def test_baseline(self):
        b=json.loads(Path(__file__).with_name('baseline.json').read_text())
        self.assertEqual(set(b),{'1','3','5'})
        for r in b.values():self.assertEqual(len(r),16);self.assertEqual(sum(x['bars'] for x in r.values()),5465227);self.assertEqual(sum(x['rollovers'] for x in r.values()),100)
