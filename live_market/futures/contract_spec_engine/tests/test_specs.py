import unittest
from decimal import Decimal
from ..spec_registry import load
from ..tick_calculator import ticks
from ..pnl_calculator import pnl
from ..position_sizing import size
from ..spec_validator import validate
from ..contract_resolver import Resolver
class Tests(unittest.TestCase):
    def setUp(self):self.s=load()['ES'];self.r=dict(asset='ES',exchange='XCME',currency='USD',unit_of_measure='IPNT',unit_of_measure_qty=50,min_price_increment=.25,contract_multiplier=None,instrument_class='F',security_type='FUT',raw_symbol='ESH6',security_update_action='A',activation='2025-01-01T00:00:00Z',expiration='2026-03-20T00:00:00Z',ts_recv='2025-12-01T00:00:00Z',ts_event='2025-12-01T00:00:00Z')
    def test_registry(self):self.assertEqual(len(load()),16);self.assertEqual(load()['SIL']['tick_value'],'5.000')
    def test_ticks(self):
        self.assertEqual(ticks(self.s,100.25),401)
        with self.assertRaises(ValueError):ticks(self.s,100.1)
    def test_pnl(self):self.assertEqual(pnl(self.s,100,101,'LONG',2,(1,2),(1,2),5,1),Decimal('65'))
    def test_cross(self):
        with self.assertRaises(ValueError):pnl(self.s,100,101,'LONG',1,(1,2),(1,3))
    def test_size(self):self.assertEqual(size(self.s,100,100,99,'LONG'),2)
    def test_outright(self):
        validate(self.s,self.r);self.r['instrument_class']='S'
        with self.assertRaises(ValueError):validate(self.s,self.r)
    def test_pit(self):
        r=Resolver([self.r]);self.assertEqual(r.at(self.s,'2025-11-30T00:00:00Z'),'UNAVAILABLE');self.assertEqual(r.at(self.s,'2025-12-01T00:00:00Z'),'MATCH_HISTORICAL_UNCERTIFIED');self.assertEqual(r.at(self.s,'2026-03-20T00:00:00Z'),'BLOCKED')
