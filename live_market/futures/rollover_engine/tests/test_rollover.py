import unittest
from ..rollover_detector import Detector
from ..position_manager import PositionManager
from ..indicator_manager import Warmup
from ..price_adjustment import ResearchAdjustment,gap
from ..rollover_calendar import baseline
from ..rollover_policy import eligible

def bar(i,m):return dict(alias='ES.c.0',publisher_id=1,instrument_id=i,ts=f'2026-01-01T00:{m:02}:00Z',open=100+i,close=100+i)
class Tests(unittest.TestCase):
    def test_baseline(self):
        r=baseline()['results'];self.assertEqual((len(r),sum(len(x['rollovers']) for x in r),sum(x['counts']['bars'] for x in r)),(16,100,5465227))
    def test_transition(self):
        d=Detector();self.assertIsNone(d.observe(bar(1,0)));self.assertIsNone(d.observe(bar(1,1)));e=d.observe(bar(2,2));self.assertEqual(e['old_identity'],(1,1));self.assertEqual(e['observed_at'],'2026-01-01T00:03:00+00:00');self.assertEqual(gap(e),1)
    def test_order(self):
        d=Detector();d.observe(bar(1,0));self.assertRaises(ValueError,d.observe,bar(2,0))
    def test_position(self):
        p=PositionManager();p.open((1,1));self.assertEqual(p.observe((1,2)),'UNRESOLVED_EXIT');self.assertEqual(p.position,(1,1));self.assertRaises(ValueError,p.open,(1,2))
    def test_warmup(self):
        w=Warmup(2);self.assertFalse(w.observe(1));self.assertTrue(w.observe(1));self.assertFalse(w.observe(2));self.assertFalse(w.observe(2,False));self.assertFalse(w.observe(2))
    def test_adjustment(self):
        a=ResearchAdjustment();a.roll(dict(old_close=100,new_open=110));self.assertEqual(a.price(110),100)
    def test_policy(self):self.assertFalse(eligible(True,True,True));self.assertTrue(eligible(True,True,False))
