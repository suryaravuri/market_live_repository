import unittest,json
from pathlib import Path
from .policy import Policy
from .schedule import trading_date,freshness
class Tests(unittest.TestCase):
    def step(self,p,i=1,g=None,allow=True,session='PROVISIONAL_OPEN'):
        return p.observe(i,session,'MATCH_HISTORICAL_UNCERTIFIED',False,g or {},['PROVISIONAL_FRESH']*2,allow,False)
    def test_short(self):
        a,b=Policy(3),Policy(3,3)
        for p in (a,b):self.step(p);self.step(p);self.step(p,g={'PROVISIONAL_OPEN':1})
        self.assertEqual(a.warm.count,1);self.assertEqual(b.warm.count,3);self.assertEqual(b.counts['reason_SHORT_GAP_OBSERVATION'],1)
    def test_roll(self):
        p=Policy(2,3);self.step(p);self.step(p);self.step(p,i=2);self.assertEqual(p.warm.count,1)
    def test_unknown(self):
        p=Policy(2,3);self.step(p);self.step(p,g={'UNKNOWN_SCHEDULE':1});self.assertEqual(p.warm.count,1)
    def test_closed(self):
        p=Policy(2);self.step(p);self.step(p,g={'PROVISIONAL_CLOSED':60});self.assertEqual(p.counts['eligible'],1)
    def test_gate(self):
        p=Policy(1);self.step(p,allow=False);self.assertEqual(p.counts['blocked'],1)
    def test_dst(self):
        self.assertEqual(str(trading_date('ES','2026-07-12T22:00:00Z')),'2026-07-13');self.assertEqual(str(trading_date('ES','2026-12-01T23:00:00Z')),'2026-12-02')
    def test_freshness(self):
        self.assertEqual(freshness('ES',{'status':'AVAILABLE','reference':'2026-07-10 20:00:00.000000000'},'2026-07-12T23:00:00Z',1),'PROVISIONAL_FRESH')
    def test_baseline(self):
        b=json.loads(Path(__file__).with_name('baseline.json').read_text());self.assertEqual(len(b),16);self.assertEqual(sum(x['bars'] for x in b.values()),5465227);self.assertEqual(sum(x['rollovers'] for x in b.values()),100)
