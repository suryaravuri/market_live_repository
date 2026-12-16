import unittest
from ..config import EXPECTED,COLUMNS,DEGRADED
class ConfigTest(unittest.TestCase):
    def test_baseline(self):self.assertEqual(sum(EXPECTED.values()),10560950)
    def test_tables(self):self.assertEqual(set(EXPECTED),set(COLUMNS))
    def test_dates(self):self.assertEqual(len(DEGRADED),len(set(DEGRADED)))
