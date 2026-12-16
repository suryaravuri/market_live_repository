import unittest,tempfile,json
from pathlib import Path
from .registry import closed,load,sha,utc,official
class Tests(unittest.TestCase):
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:self.assertEqual(load(Path(d)),[])
    def test_domain(self):self.assertFalse(official('https://www.cmegroup.com.evil.test/'))
    def test_approval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); b=b'test fixture only'; h=sha(b); (p/h).write_bytes(b)
            r=dict(sha256=h,url='https://www.cmegroup.com/test',root='ES',state='CLOSED',start='2026-01-01T00:00Z',end='2026-01-01T01:00Z',effective_from='2026-01-01T00:00Z',effective_to='2026-01-02T00:00Z',reviewer='test',locator='test',rationale='test',approved=True,reviewed_at='2026-01-02T00:00Z')
            f=p/'approvals.json';f.write_text(json.dumps([r]));rows=load(p);a,b=utc(r['start']),utc(r['end']);self.assertTrue(closed(rows,'ES',a,b));self.assertFalse(closed(rows,'MNG',a,b));f.write_text(json.dumps([r,{**r,'state':'OPEN'}]));self.assertRaises(ValueError,load,p);f.write_text(json.dumps([r]));(p/h).write_bytes(b'changed');self.assertRaises(ValueError,load,p)
