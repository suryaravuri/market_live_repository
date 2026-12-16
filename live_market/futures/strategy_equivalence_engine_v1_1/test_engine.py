import unittest,time,json,tempfile
from pathlib import Path
from .fast import audit,Cache,v1
from .pipeline import atomic,digest,paths,load_done
from ..unified_indicator_engine.validation import vectors
class Tests(unittest.TestCase):
    def rows(self,name='oscillating'):return [dict(r,eligible=i>=199) for i,r in enumerate(vectors(name))]
    def test_regression(self):
        for name in ('oscillating','gap','flat'):
            r=self.rows(name);a=[];b=[];key=('TEST',0,r[250]['ts']);target={key:{'signals':['UP','UP']}}
            t=time.perf_counter();x=v1.audit(r,'TEST',0,.25,50,target,a.append,100);old=time.perf_counter()-t
            t=time.perf_counter();y=audit(r,'TEST',0,.25,50,target,b.append,100);new=time.perf_counter()-t
            self.assertEqual(x,y);self.assertEqual(a,b);print(name,'V1',round(old,3),'V1.1',round(new,3),flush=True)
    def test_cache(self):
        r=self.rows();c=Cache();a=c.prepare(r);b=c.prepare([dict(x,eligible=False) for x in r]);self.assertIs(a,b);self.assertEqual(c.hits,1);r[-1]['close']+=.01;self.assertIsNot(c.prepare(r),a)
    def test_prefix(self):
        import pandas as pd
        r=self.rows();a=v1.prepare(r[:120]);b=v1.prepare(r)
        for p in a:
            for m,x in a[p].items():
                y=b[p][m].iloc[:len(x)];pd.testing.assert_frame_equal(x.isna(),y.isna());pd.testing.assert_frame_equal(x.astype(object).where(x.notna(),None),y.astype(object).where(y.notna(),None),check_dtype=False,check_exact=False,atol=1e-8,rtol=0)
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);c={'gzip':False};p,a=paths(folder,'ES',False);self.assertIsNone(load_done(folder,'ES',c));a.write_text('test');atomic(p,dict(alias='ES',config=c,anomaly_sha256=digest(a)));self.assertIsNotNone(load_done(folder,'ES',c));a.write_text('changed');self.assertRaises(ValueError,load_done,folder,'ES',c)
if __name__=='__main__':unittest.main()
