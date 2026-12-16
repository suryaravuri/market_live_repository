import unittest
from unittest.mock import patch
from decimal import Decimal
import pandas as pd
from .audit import audit,reference,reset_reason
from ..trade_event_aggregation_engine.test_engine import rows,Tests as V1Tests
class Tests(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(reference([100]*20),(Decimal(100),Decimal(100)))
    def test_reset(self):
        a=dict(contract_segment=1,session='a',end=1,observed=5,suspect_observed=0);b=dict(a,ts=1,session='b')
        self.assertIsNone(reset_reason('contract_retention',a,b,5));self.assertEqual(reset_reason('session_reset',a,b,5),'SESSION');self.assertEqual(reset_reason('gap_sensitive',a,dict(b,ts=2),5),'UNRESOLVED_GAP');self.assertEqual(reset_reason('contract_retention',a,dict(b,contract_segment=2),5),'ROLLOVER')
    def test_sparse(self):
        with patch('live_market.futures.trade_event_aggregation_engine_v2.audit.START','2026-02-03T15:00Z'),patch('live_market.futures.trade_event_aggregation_engine_v2.audit.END','2026-02-03T17:00Z'):
            events=[];r=audit(rows(),'ES.c.0',events.append);self.assertEqual(r['financial_backtest'],'BLOCKED');self.assertGreater(r['counts']['5/observed_event/contract_retention/rows'],r['counts']['5/strict/contract_retention/rows']);self.assertTrue(any(e['kind']=='empty_bucket' for e in events));self.assertEqual(r,audit(rows(),'ES.c.0',lambda x:None))
