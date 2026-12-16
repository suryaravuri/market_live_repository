import unittest
from .registry import utc,covered,closure_verified,missing_class,load
from .audit import inventory
from unittest.mock import patch
class Tests(unittest.TestCase):
    def test_registry(self):self.assertFalse(load()['historical_verified'])
    def test_effective(self):
        self.assertFalse(covered(dict(effective_from=None,effective_to=None),utc('2026-01-01T00:00Z'),utc('2026-01-02T00:00Z')))
    def test_closure(self):self.assertFalse(closure_verified('ES',None,None))
    def test_missing(self):self.assertEqual(missing_class('PROVISIONAL_OPEN'),'OPEN_NO_TRADE_OR_OMISSION_UNRESOLVED')
    def test_inventory(self):
        with patch(__package__+'.audit.START','2026-01-05T00:00Z'),patch(__package__+'.audit.END','2026-01-05T00:04Z'),patch(__package__+'.audit.resolve',return_value=(None,'PROVISIONAL_OPEN')):
            r=inventory([dict(ts='2026-01-05T00:01Z',publisher_id=1,instrument_id=1),dict(ts='2026-01-05T00:03Z',publisher_id=1,instrument_id=2)],'ES.c.0',lambda x:None)
            self.assertEqual(r['missing_minutes'],2);self.assertEqual(r['ROLLOVER_UNRESOLVED'],1)
    def test_timezone(self):
        with self.assertRaises(ValueError):utc('2026-01-01')
