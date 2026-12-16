import unittest
from ..session_resolver import resolve
from ..timezone_manager import utc
from ..candle_gap_detector import Gaps
from ..freshness_engine import classify
from ..session_policy import eligible
class Tests(unittest.TestCase):
    def test_winter(self):self.assertEqual(str(resolve('ES','2026-01-11T23:00:00Z')[0]),'2026-01-12')
    def test_summer(self):self.assertEqual(resolve('ES','2026-08-09T22:00:00Z')[1],'PROVISIONAL_OPEN')
    def test_break(self):self.assertEqual(resolve('ES','2026-08-10T21:30:00Z')[1],'PROVISIONAL_CLOSED')
    def test_holiday(self):self.assertEqual(resolve('CL','2026-11-26T15:00:00Z')[1],'UNKNOWN_SCHEDULE')
    def test_gap(self):
        g=Gaps();g.observe('ES',utc('2026-08-10T15:00:00Z'),1);self.assertEqual(g.observe('ES',utc('2026-08-10T15:03:00Z'),1),{'PROVISIONAL_OPEN':2})
    def test_freshness(self):self.assertEqual(classify({'status':'STALE','reference':'2026-08-07 20:00:00.000000000'},'2026-08-10T15:00:00Z'),'PROVISIONAL_FRESH')
    def test_policy(self):self.assertFalse(eligible('PROVISIONAL_OPEN','MATCH_HISTORICAL_UNCERTIFIED',True,False,[]))
