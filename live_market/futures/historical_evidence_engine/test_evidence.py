import unittest,json
from .pipeline import coverage,REPO,digest,ALIASES
class Tests(unittest.TestCase):
 def test_hashes(self):
  self.assertTrue(all(digest(REPO/k)==v for k,v in json.loads((REPO/'manifest.json').read_text()).items()))
 def test_coverage(self):self.assertTrue(coverage([('2025-12-01','2026-12-05')],'2025-12-01','2026-12-05'))
 def test_gap(self):self.assertFalse(coverage([('2025-12-01','2026-01-01'),('2026-01-02','2026-12-05')],'2025-12-01','2026-12-05'))
 def test_aliases(self):self.assertEqual(len(set(ALIASES)),16)
 def test_boundary(self):self.assertEqual(len(json.loads((REPO/'boundary.json').read_text())),4)
