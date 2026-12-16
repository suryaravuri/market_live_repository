import unittest,tempfile,json,gzip
from pathlib import Path
import pandas as pd
from .audit import audit,bucket_evidence,validate,Cache,v1,views_at,completed,diff,last,resolve
from .pipeline import atomic,digest,load_done,paths
from ..unified_indicator_engine.validation import vectors

class Tests(unittest.TestCase):
    def rows(self,name='oscillating'):
        r=[dict(x,eligible=i>=199) for i,x in enumerate(vectors(name))]
        for x in r:x['session']=str(resolve('ES',pd.Timestamp(x['ts']).to_pydatetime())[0])
        return r
    def raw(self,rows):
        d=pd.DataFrame(rows);d.ts=pd.to_datetime(d.ts,utc=True);d['session_vwap']=((d.high+d.low+d.close)/3*d.volume).cumsum()/d.volume.cumsum();return d
    def test_partial(self):
        d=self.raw(self.rows()[:10]);d=d.drop(index=2);cut=d.ts.iloc[-1]+pd.Timedelta(minutes=1)
        e=bucket_evidence(d,5,d.ts.iloc[0],cut,'ES');self.assertEqual(e['observed'],4);self.assertFalse(e['complete']);self.assertEqual(sum(e['missing'].values()),1)
        self.assertEqual(len(completed(d,5,cut)),2)
    def test_complete_ohlcv(self):
        d=self.raw(self.rows()[:10]);cut=d.ts.iloc[-1]+pd.Timedelta(minutes=1);a=last(completed(d,5,cut));e=bucket_evidence(d,5,a['ts'],cut,'ES');self.assertTrue(e['complete']);self.assertFalse(diff(a,e['ohlcv'],('ts','open','high','low','close','volume','session_vwap')))
    def test_future_excluded(self):
        r=self.rows();d=self.raw(r);cut=d.ts.iloc[222]+pd.Timedelta(minutes=1)
        for m in v1.FRAMES:
            self.assertFalse(diff(last(completed(d,m,cut)),last(completed(d.iloc[:223],m,cut))))
        a=views_at(v1.prepare(r[:223]),cut);b=views_at(v1.prepare(r),cut)
        for p in a:
            for m in a[p]:self.assertFalse(diff(last(a[p][m]),last(b[p][m])))
    def test_rollover_rejected(self):
        self.assertRaises(ValueError,validate,self.raw(self.rows('rollover')))
    def test_duplicate_rejected(self):
        r=self.rows();r.insert(1,r[0]);self.assertRaises(ValueError,validate,self.raw(r))
    def test_session(self):
        a=resolve('ES',pd.Timestamp('2026-01-05T22:59Z').to_pydatetime())[0];b=resolve('ES',pd.Timestamp('2026-01-05T23:00Z').to_pydatetime())[0];self.assertNotEqual(a,b)
    def test_counts(self):
        r=self.rows('gap');events=[];c=audit(r,'ES.c.0',3,.25,50,{},events.append,100,Cache(),1);self.assertEqual(c['eligible'],221);self.assertEqual(c['aggregation_sampled'],3);self.assertEqual(c['aggregation/5/compared'],3);self.assertEqual(c['bucket/5/missing_slots_in_observed_buckets'],sum(v for k,v in c.items() if k.startswith('bucket/5/missing/')));self.assertEqual(c['strategy/production/breakout/actionable'],0)
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);config={'gzip':True};p,a=paths(folder,'ES.c.0',True)
            with gzip.open(a,'wt') as f:f.write('{}\n')
            r=dict(alias='ES.c.0',config=config,anomaly_sha256=digest(a));atomic(p,r);self.assertEqual(load_done(folder,'ES.c.0',config),r)
            with a.open('ab') as f:f.write(b'x')
            self.assertRaises(ValueError,load_done,folder,'ES.c.0',config)
if __name__=='__main__':unittest.main()
