import unittest,math
from .engine import Engine,batch,PROFILES
from .validation import vectors,compare
from ..session_calendar_engine_v2.policy import Policy
class Tests(unittest.TestCase):
    def test_reference(self):
        for name in ('flat','rising','falling','oscillating','gap','rollover'):
            r=compare(list(vectors(name)));self.assertTrue(r['legacy_pass'],name);self.assertTrue(r['canonical_pass'],name)
    def test_recovery(self):
        rows=list(vectors('oscillating'))
        for p in PROFILES:
            e=Engine(p);a=[e.update(b,session='test') for b in rows[:211]];e=Engine.restore(e.checkpoint());a.extend(e.update(b,session='test') for b in rows[211:]);self.assertEqual(a,batch(rows,p))
    def test_prefix(self):
        rows=list(vectors('oscillating'))
        for p in PROFILES:self.assertEqual(batch(rows[:210],p),batch(rows,p)[:210])
    def test_policy(self):
        rows=list(vectors('oscillating'))
        for tol in (0,1,3,5):
            for gap in (1,3,5,6):
                for unknown in (0,1):
                    p=Policy(200,tol);e=Engine();ident=(1,1)
                    for b in rows[:200]:
                        _,r=p.observe(ident,'PROVISIONAL_OPEN','MATCH_HISTORICAL_UNCERTIFIED',False,{},[],True,False);e.update(b,resets=r)
                    _,r=p.observe(ident,'PROVISIONAL_OPEN','MATCH_HISTORICAL_UNCERTIFIED',False,{'PROVISIONAL_OPEN':gap,'UNKNOWN_SCHEDULE':unknown},[],True,False)
                    self.assertEqual(e.update(rows[200],resets=r)['ema200'] is None,bool(unknown or gap>tol))
    def test_rollover(self):
        a=batch(list(vectors('rollover')));self.assertIsNone(a[210]['ema9']);self.assertIsNone(a[210]['atr']);self.assertIsNotNone(a[209]['ema200'])
    def test_reference_rolling(self):
        rows=list(vectors('oscillating'));a=batch(rows);w=rows[:20];self.assertAlmostEqual(a[20]['support'],min(b['low'] for b in w));self.assertAlmostEqual(a[20]['resistance'],max(b['high'] for b in w));self.assertAlmostEqual(a[20]['vwap'],sum(b['close'] for b in rows[:21])/21);self.assertEqual(a[20]['relative_volume'],1)
    def test_invalid(self):
        e=Engine();b=next(vectors('flat'));e.update(b)
        with self.assertRaises(ValueError):e.update(b)
        c=e.checkpoint();c['payload']+=' '
        with self.assertRaises(ValueError):Engine.restore(c)
    def test_session(self):
        rows=list(vectors('rising'));e=Engine();e.update(rows[0],session='a');v=e.update(rows[1],session='b');self.assertAlmostEqual(v['vwap'],rows[1]['close'])
if __name__=='__main__':unittest.main()
