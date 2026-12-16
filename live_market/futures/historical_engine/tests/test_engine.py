import unittest
from ..engine import Timeline,Rollover,end_bar
from ..quality import quality
T='2026-01-01T00:00:00Z'; U='2026-01-01T00:01:00Z'; V='2026-01-01T00:02:00Z'
def event(t=U,action='NEW',value=10,seq=1):return dict(ts_recv=t,ts_event=T,ts_ref=T,sequence=seq,action=action,value=value,kind='OPEN_INTEREST')
class Tests(unittest.TestCase):
    def test_future(self):
        x=Timeline([event()]);x.advance(T);self.assertEqual(x.latest('OPEN_INTEREST',72)['status'],'UNAVAILABLE');x.advance(U);self.assertEqual(x.latest('OPEN_INTEREST',72)['value'],10)
    def test_delete(self):
        x=Timeline([event(),event(V,'DELETE',None,2)]);x.advance(V);self.assertEqual(x.latest('OPEN_INTEREST',72)['status'],'UNAVAILABLE')
    def test_conflict(self):
        x=Timeline([event(),event(value=20)]);x.advance(U);self.assertEqual(x.latest('OPEN_INTEREST',72)['status'],'AMBIGUOUS')
    def test_stale(self):
        x=Timeline([event()]);x.advance(V);self.assertEqual(x.latest('OPEN_INTEREST',.01)['status'],'STALE')
    def test_roll(self):
        x=Rollover();self.assertFalse(x.observe('ES',(1,2),T));self.assertTrue(x.observe('ES',(1,3),U));self.assertRaises(ValueError,x.observe,'ES',(1,4),U)
    def test_bar(self):self.assertEqual(end_bar(T),'2026-01-01T00:01:00+00:00')
    def test_quality(self):self.assertTrue(quality('2026-03-15')['known_degraded']);self.assertFalse(quality(T)['calendar_verified'])
