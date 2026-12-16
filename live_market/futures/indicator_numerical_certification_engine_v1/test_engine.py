"""Offline unit fixtures only; no tests issue DB/API calls or create historical evidence."""
import json
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
from unittest.mock import patch
import numpy as np
import pandas as pd
from collections import Counter
from .audit import (strategies, audit, fixture_audit, fixtures, prepare, sequences, calculate, at, view_frame, prefix_check, ALL_FIELDS, POLICIES, PROFILES, FRAMES)
from .reference import batch, stable_bands, decimal_bands, independent_vwap, FIELDS, BB
from .pipeline import ALIASES, PILOT, expected_inputs, offline
from ..trade_event_aggregation_engine_v2.pipeline import atomic,verify,digest
from ..unified_indicator_engine_v1_1.engine import Engine
from ..futures_analysis import analyze
from ..trade_event_aggregation_engine.test_engine import rows as sparse_fixture

def bar_rows(n=240,start='2026-02-03T15:00Z'):
    """Synthetic unit-test fixture, never loaded as historical data."""
    return [dict(ts=t,alias='ES.c.0',publisher_id=1,instrument_id=2,session='test',
                 open=7700+(i%13)*.25,high=7701+(i%13)*.25,low=7699+(i%13)*.25,
                 close=7700+(i%13)*.25,volume=i%19)
            for i,t in enumerate(pd.date_range(start,periods=n,freq='min'))]

class Tests(unittest.TestCase):
    def test_all_archived_cases(self):
        events=[];r=fixture_audit(events.append)
        self.assertEqual(len(events),64)
        for key in ('cases','saved_over_tolerance','stable_decimal_pass','saved_stream_decimal_pass','saved_pandas_decimal_fail'):
            self.assertEqual(r['counts'][key],64)
        self.assertEqual(len({tuple(x[k] for k in ('policy','minutes','ts','field')) for x in events}),64)
        for x in events:
            self.assertEqual(len(x['window']),20)
            self.assertEqual(x['tolerance'],1e-8)

    def test_large_price_low_volatility(self):
        for base in (0.,7733.,40000.,100000000.):
            x=np.array([base+np.sin(i*.17)*.01 for i in range(90)])
            ref=stable_bands(x)
            self.assertTrue(np.isnan(ref[:19]).all())
            for i in range(19,len(x)):
                d=decimal_bands(x[i-19:i+1])
                self.assertTrue(all(abs(Decimal.from_float(float(v))-r)<=Decimal('0.00000001') for v,r in zip(ref[i],d)))
        self.assertTrue(np.array_equal(stable_bands([100.]*20)[-1],[100.]*3))

    def test_full_batch_vs_stream_and_production_formula(self):
        d=pd.DataFrame(bar_rows());d['end']=d.ts+pd.Timedelta(minutes=1)
        d['last']=d.ts;d['observed']=1;d['suspect_observed']=0;d['contract_segment']=1
        d['session_vwap']=independent_vwap(d.high,d.low,d.close,d.volume,d.session)
        d['independent_session_vwap']=d.session_vwap
        _,age,values=calculate(d,'contract_retention',1)
        np.testing.assert_allclose(values['stable'][list(FIELDS)],values['stream'][list(FIELDS)],rtol=0,atol=1e-8,equal_nan=True)
        actual=analyze(d)
        for field in ('ema9','ema20','ema50','ema200','rsi','macd','macd_signal','atr','support','resistance','relative_volume','bb_upper','bb_lower'):
            np.testing.assert_allclose(actual[field],values['pandas'][field],rtol=0,atol=0,equal_nan=True)
        self.assertEqual(age[-1],len(d))
        self.assertEqual(values['stable'].ema200.first_valid_index(),199)
        self.assertEqual(values['stable'].rsi.first_valid_index(),14)
        self.assertEqual(values['stable'].macd_signal.first_valid_index(),33)
        self.assertEqual(values['stable'].atr.first_valid_index(),13)
        self.assertEqual(values['stable'].support.first_valid_index(),20)

    def test_independent_vwap(self):
        a=independent_vwap([10,20,40,50],[10,20,40,50],[10,20,40,50],[1,3,2,0],[1,1,2,2])
        np.testing.assert_array_equal(a,[10,17.5,40,40])
        d=pd.DataFrame(bar_rows(60));d.loc[30:,'session']='next';d.loc[30:,'volume']=3
        reset=[i in (0,10,40) for i in range(len(d))]
        stable,_=batch(d,reset)
        e=Engine();v=[e.update(r,session=r['session'],resets=('test',) if reset[i] else ())['vwap'] for i,r in enumerate(d.to_dict('records'))]
        np.testing.assert_allclose(stable.vwap,np.array(v,dtype=float),rtol=0,atol=1e-8,equal_nan=True)
        self.assertAlmostEqual(stable.vwap.iat[30],(d.high.iat[30]+d.low.iat[30]+d.close.iat[30])/3)
        self.assertTrue(np.isnan(stable.vwap.iat[0]))

    def test_session_gap_rollover_and_causality(self):
        rows=bar_rows(180,'2026-02-03T21:00Z')
        # skip minute, cross Chicago session, then change identity, then return to old identity
        rows=[r for i,r in enumerate(rows) if i!=5]
        for i in range(150,160):rows[i]['instrument_id']=3
        raw=prepare(rows,'ES.c.0')
        self.assertEqual(raw.contract_segment.nunique(),3)
        first=raw[raw.contract_segment==1]
        fs=sequences(first,'ES')
        for p in POLICIES:
            for m in FRAMES:
                d=fs[p][m];self.assertTrue((d['last']+pd.Timedelta(minutes=1)<=d.end).all())
                for q in PROFILES:
                    _,age,vals=calculate(d,q,m)
                    frame=view_frame(d,vals['stream'],age)
                    cut=first.ts.iloc[121]+pd.Timedelta(minutes=1)
                    self.assertTrue((at(frame,cut).end<=cut).all())
        # Explicit each profile's reset semantics on 1m same aggregate sequence.
        d=fs['observed_event'][1]
        ar,_,_=calculate(d,'contract_retention',1);sr,_,_=calculate(d,'session_reset',1);gr,_,_=calculate(d,'gap_sensitive',1);er,_,_=calculate(d,'evidence_aware',1)
        self.assertEqual(ar.count('INITIAL'),1);self.assertNotIn('SESSION',ar)
        self.assertIn('SESSION',sr);self.assertIn('UNRESOLVED_GAP',gr);self.assertEqual(gr,er)

    def test_sparse_full_matrix_and_determinism(self):
        # Using a non-ES alias prevents claiming historical fixture replay in unit data.
        rows=[dict(r,alias='MES.c.0') for r in sparse_fixture()]
        a=audit(rows,'MES.c.0',lambda x:None);b=audit(rows,'MES.c.0',lambda x:None)
        self.assertEqual(a,b);self.assertEqual(a['financial_backtest'],'BLOCKED')
        self.assertEqual(len(a['fingerprints']),4*4*4*3)
        self.assertEqual(a['numerical_checks']['stable_stream_over_tolerance'],0)
        self.assertGreater(a['counts']['5/observed_event/contract_retention/rows'],a['counts']['5/strict/contract_retention/rows'])

    def test_actual_prefix_reaggregation(self):
        rows=[dict(r,alias='MES.c.0') for r in bar_rows(130)]
        r=audit(rows,'MES.c.0',lambda x:None)
        self.assertEqual(r['numerical_checks']['prefix_failures'],0)
        self.assertEqual(r['numerical_checks']['prefix_strategy_failures'],0)
        self.assertEqual(r['counts']['prefix/checks'],64)
        self.assertGreater(r['counts']['prefix/strategy_checks'],0)

    def test_mature_real_evaluator_and_strategy_difference(self):
        cut=pd.Timestamp('2026-02-03T20:00Z')
        views={name:{} for name in ('pandas','stable','stream')}
        for m in FRAMES:
            d=pd.DataFrame(bar_rows(60))
            d['ts']=pd.date_range(end=cut-pd.Timedelta(minutes=m),periods=60,freq=f'{m}min')
            d['end']=d.ts+pd.Timedelta(minutes=m);d['last']=d.end-pd.Timedelta(minutes=1)
            d['observed']=m;d['expected']=m;d['suspect_observed']=0;d['contract_segment']=1
            d['session_vwap']=independent_vwap(d.high,d.low,d.close,d.volume,d.session)
            d['independent_session_vwap']=d.session_vwap
            _,age,values=calculate(d,'contract_retention',m)
            for name in views:views[name][m]=view_frame(d,values[name],age)
        raw=views['stream'][1].iloc[-1:]
        c=Counter();events=[]
        strategies(raw,views,set(),'ES.c.0','strict','contract_retention',.25,50.,100,c,events.append)
        for strat in ('breakout','pullback20','pullback50'):
            self.assertEqual(c[f'strategy/strict/contract_retention/stable_vs_stream/{strat}/both_ready'],1)
            self.assertEqual(c[f'strategy/strict/contract_retention/stable_vs_stream/{strat}/different'],0)
        # Inject a unit-test-only indicator change, verify actual evaluator sensitivity.
        views['stable'][60].loc[59,'ema50']=np.nan
        c=Counter();events=[]
        strategies(raw,views,set(),'ES.c.0','strict','contract_retention',.25,50.,100,c,events.append)
        self.assertTrue(any(x['kind']=='strategy_difference' and 'coverage' in x['differences'] for x in events))
    def test_stream_recovery(self):
        rows=bar_rows();e=Engine()
        for r in rows[:123]:e.update(r,session=r['session'])
        other=Engine.restore(e.checkpoint())
        for r in rows[123:]:self.assertEqual(e.update(r,session=r['session']),other.update(r,session=r['session']))

    def test_checkpoint_integrity_and_config(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);a='ES.c.0';config={'test':True}
            atomic(p/(a+'.json'),dict(alias=a,config=config))
            (p/(a+'.jsonl.gz')).write_bytes(b'test')
            atomic(p/(a+'.checkpoint.json'),dict(report=digest(p/(a+'.json')),events=digest(p/(a+'.jsonl.gz'))))
            self.assertIsNotNone(verify(p,a,config))
            with self.assertRaises(ValueError):verify(p,a,{})
            (p/(a+'.jsonl.gz')).write_bytes(b'changed')
            with self.assertRaises(ValueError):verify(p,a,config)

    def test_reconciliation_gate(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'summary.json';h='a'*64
            doc=dict(config={'dataset_id':'frozen'},instruments={'ES.c.0':{'comparison':dict(equal=True,left_sha256=h,right_sha256=h,left_rows=1,right_rows=1)}})
            atomic(p,doc);self.assertEqual(expected_inputs(p,'frozen',['ES.c.0'])['ES.c.0']['rows'],1)
            with self.assertRaises(ValueError):expected_inputs(p,'wrong',['ES.c.0'])
            doc['instruments']['ES.c.0']['comparison']['equal']=False;atomic(p,doc)
            with self.assertRaises(ValueError):expected_inputs(p,'frozen',['ES.c.0'])
        self.assertEqual(len(ALIASES),16);self.assertEqual(len(PILOT),5)

    def test_offline_no_db(self):
        with tempfile.TemporaryDirectory() as t,patch('live_market.futures.indicator_numerical_certification_engine_v1.pipeline.fetch',side_effect=AssertionError('DB access')):
            offline(Path(t));r=json.loads((Path(t)/'es_saved_cases.json').read_text())
            self.assertEqual(r['status'],'OFFLINE_FIXTURE_ONLY');self.assertEqual(r['financial_backtest'],'BLOCKED')

if __name__=='__main__':unittest.main()
