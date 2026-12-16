"""All generated rows are unit-test fixtures, never historical evidence."""
import copy,gzip,json,tempfile,unittest
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
from . import TOLERANCE
from .audit import (audit,compare_group,prefix_check,frame_plan,exact_frame_equal,calculate,view_frame,prepare,sequences,SCHEMA,ALL_FIELDS,CONTEXTS,fixtures,encode)
from .export import Exporter,expand_event,expand_file
from .reference import cached_bands,adjudicate
from .regression import baseline,regression
from .pipeline import verify_v11,review_zip,atomic,digest
from ..indicator_numerical_certification_engine_v1 import audit as old
from ..indicator_numerical_certification_engine_v1.test_engine import bar_rows
from ..indicator_numerical_certification_engine_v1.reference import adjudicate as original_adjudicate

def fixture(n=150):
    return [dict(x,alias='MES.c.0') for x in bar_rows(n)]

def views(d,profile='contract_retention',m=1):
    _,age,v=calculate(d,profile,m)
    return {name:view_frame(d,x,age) for name,x in v.items()}

class Tests(unittest.TestCase):
    def test_empty_prefix_all_16_contexts_regression(self):
        # Exact failure shape from user ES: nonempty full schema with typed columns,
        # zero observed prefix rows and object-typed empty aggregate frame.
        raw=prepare(fixture(130),'MES.c.0');seq=sequences(raw,'MES')
        c=Counter();events=[];before=Counter();prev=[]
        for q in ('session_reset','contract_retention','gap_sensitive','evidence_aware'):
            for m in (1,5,15,60):
                d=seq['strict'][m];full=views(d,q,m)
                empty=pd.DataFrame(columns=(*SCHEMA,'independent_session_vwap'))
                cutoff=pd.Timestamp('2026-06-19T02:02:00Z') if d.empty else d.ts.iloc[0]-pd.Timedelta(minutes=1)
                old.prefix_check(full,empty,q,m,cutoff,'ES.c.0','evidence_aware',before,prev.append)
                prefix_check(full,empty,q,m,cutoff,'ES.c.0','evidence_aware',c,events.append)
        self.assertEqual(before['prefix/failures'],16)
        self.assertEqual(c['prefix/checks'],16);self.assertEqual(c['prefix/empty_equal'],16);self.assertEqual(c['prefix/failures'],0);self.assertFalse(events)

    def test_real_prefix_failure_not_suppressed(self):
        d=sequences(prepare(fixture(),'MES.c.0'),'MES')['strict'][1];full=views(d);cut=d.end.iloc[20]
        partial=d.iloc[:21].copy();partial.loc[20,'close']+=.25
        c=Counter();events=[]
        prefix_check(full,partial,'contract_retention',1,cut,'MES.c.0','strict',c,events.append)
        self.assertEqual(c['prefix/failures'],1);self.assertIn('close',events[0]['checks'])
        prefix_check(full,partial.iloc[:-1],'contract_retention',1,cut,'MES.c.0','strict',c,events.append)
        self.assertEqual(c['prefix/failures'],2)

    def test_exact_grouping_and_sign_of_zero(self):
        a=pd.DataFrame(dict(x=[0.]));b=pd.DataFrame(dict(x=[-0.]))
        self.assertFalse(exact_frame_equal(a,b))
        seq=sequences(prepare(fixture(),'MES.c.0'),'MES');p=Counter()
        groups=frame_plan(seq,1,p)
        self.assertEqual(sum(len(x[2]) for x in groups),16)
        self.assertLess(len(groups),16)

    def test_decimal_cache_exact(self):
        cached_bands.cache_clear()
        case=fixtures()['cases'][0];w=case['window']
        v={'pandas':case['expected_pandas'],'stream':case['actual_engine'],'stable':case['actual_engine']}
        for field in ('bb_upper','bb_lower'):
            self.assertEqual(adjudicate(w,field,v),original_adjudicate(w,field,v))
        self.assertEqual(cached_bands.cache_info().hits,1)
        w2=w.copy();w2[0]=np.nextafter(w2[0],np.inf)
        adjudicate(w2,'bb_upper',v);self.assertEqual(cached_bands.cache_info().misses,2)

    def test_lossless_comparator_all_contexts_and_export_modes(self):
        d=sequences(prepare(fixture(50),'MES.c.0'),'MES')['strict'][1]
        _,age,vals=calculate(d,'contract_retention',1)
        # Force both known legacy errors and a stable mismatch in this unit test;
        # exact historical Windows evidence is independently preserved.
        vals['pandas'].loc[20:23,'bb_upper']+=1e-6
        vals['pandas'].loc[20:23,'bb_lower']-=1e-6
        vals['stable'].loc[25,'ema20']+=1e-6
        contexts=list(CONTEXTS);old_events=[];old_counts=Counter();old_max={}
        for p,q in contexts:old.compare(d,vals,age,'MES.c.0',p,q,1,.25,old_events.append,old_counts,old_max,{},set())
        bundles=[];counts=Counter();maxima={}
        compare_group(d,vals,age,'MES.c.0',contexts,1,.25,bundles.append,counts,maxima,{},set())
        self.assertEqual(counts,old_counts);self.assertEqual(maxima,old_max)
        expected=Counter(map(encode,old_events))
        for mode in ('full','compact','summary'):
            stream=[];sink=Exporter(stream.append,mode)
            for x in bundles:sink(x)
            actual=Counter(encode(e) for line in stream for e in expand_event(json.loads(line)))
            self.assertEqual(sink.stats['logical_records'],sum(expected.values()))
            if mode!='summary':self.assertEqual(actual,expected)
            else:
                self.assertEqual(sink.stats['omitted_legacy_bb_logical_records'],sum(expected.values())-sum(actual.values()))
                self.assertTrue(any(json.loads(k)['field']=='ema20' for k in actual))
            if mode=='compact':self.assertLess(sink.stats['physical_records'],sink.stats['logical_records'])

    def test_full_matrix_v1_regression(self):
        # Gap and rollover, different identity and session boundaries.
        rows=fixture(180);rows.pop(5)
        for x in rows[-20:]:x['instrument_id']=3
        a=[];b=[];r1=old.audit(rows,'MES.c.0',a.append);r2=audit(rows,'MES.c.0',b.append)
        self.assertTrue(regression(r1,r2,strict_config=False)['passed'])
        self.assertEqual(Counter(encode(x) for x in a if x['kind']!='prefix_failure'),Counter(encode(y) for x in b for y in expand_event(x) if y['kind']!='prefix_failure'))
        self.assertEqual(r2['numerical_checks']['matrix_combinations'],64)
        self.assertEqual(r2['financial_backtest'],'BLOCKED')
        self.assertLess(r2['optimization']['unique_indicator_calculations'],r2['optimization']['logical_indicator_calculations'])

    def test_baseline_provenance_and_incompatibility(self):
        r,p=baseline();self.assertEqual(r['numerical_checks']['es_historical_seen'],64)
        self.assertEqual(r['numerical_checks']['prefix_failures'],16)
        self.assertTrue(regression(r,r)['passed'])
        other=copy.deepcopy(r);other['config']['step']+=1
        self.assertEqual(regression(r,other)['status'],'NOT_COMPARABLE')

    def test_es_target_replay_exact(self):
        # Use authentic 20-close archived windows; build the other fields
        # as explicitly synthetic unit fixtures, not as historical candles.
        case=fixtures()['cases'][0];t=pd.Timestamp(case['ts'])
        rows=bar_rows(20,start=t-pd.Timedelta(minutes=19))
        for row,close in zip(rows,case['window']):
            row.update(open=close,high=close,low=close,close=close,volume=1)
        d=pd.DataFrame(rows);d['end']=d.ts+pd.Timedelta(minutes=1);d['last']=d.ts
        d['observed']=1;d['suspect_observed']=0;d['contract_segment']=1;d['session_vwap']=1.;d['independent_session_vwap']=1.
        _,age,vals=calculate(d,'session_reset',1)
        f=case['field'];vals['pandas'].loc[19,f]=case['expected_pandas'];vals['stream'].loc[19,f]=case['actual_engine']
        c=Counter();seen=set();events=[]
        from .audit import casekey
        compare_group(d,vals,age,'ES.c.0',[(case['policy'],'session_reset')],1,.25,events.append,c,{}, {casekey(case):case},seen)
        self.assertEqual(c['es_historical/pandas_mismatch_reproduced'],1);self.assertEqual(c['es_historical/exact_pandas_match'],1);self.assertEqual(c['es_historical/exact_stream_match'],1)

    def test_checkpoint_and_review_zip(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);a='ES.c.0';config={'export':'compact'}
            atomic(p/(a+'.json'),{'alias':a,'config':config})
            (p/(a+'.jsonl.gz')).write_bytes(b'event_stream')
            (p/(a+'.review.jsonl')).write_text('{}\n')
            atomic(p/(a+'.checkpoint.json'),{'report':digest(p/(a+'.json')),'events':digest(p/(a+'.jsonl.gz')),'review':digest(p/(a+'.review.jsonl'))})
            self.assertEqual(verify_v11(p,a,config)['alias'],a)
            for n in ('manifest.json','summary.json','metrics.csv'):(p/n).write_text('{}')
            review_zip(p,{a:{}})
            import zipfile
            with zipfile.ZipFile(p/'review.zip') as z:self.assertNotIn(a+'.jsonl.gz',z.namelist());self.assertIn(a+'.review.jsonl',z.namelist())
            (p/(a+'.review.jsonl')).write_text('changed')
            with self.assertRaises(ValueError):verify_v11(p,a,config)

if __name__=='__main__':unittest.main()
