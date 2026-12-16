import unittest
from live_market.futures.validation.rules_v2 import stamp,spec,enum_map,SPECS
class Rules(unittest.TestCase):
    def test_precision(self):self.assertLess(stamp('2026-01-01T00:00:00.000000001Z'),stamp('2026-01-01 00:00:00.000000002+00:00'))
    def test_invalid(self):
        with self.assertRaises(ValueError):stamp('2026-02-30T00:00:00Z')
    def test_all(self):
        for asset,(e,u,q,t) in SPECS.items():self.assertEqual(spec(asset+'.c.0',asset,e,'USD',u,q,t,None)['multiplier'],str(q))
    def test_conflict(self):
        with self.assertRaises(ValueError):spec('ES.c.0','ES','XCME','USD','IPNT',50,.25,1)
    def test_enum(self):
        from enum import IntEnum
        class E(IntEnum):NEW=1
        self.assertEqual(enum_map(E,[1,2]),{1:'NEW',2:'UNKNOWN'})
