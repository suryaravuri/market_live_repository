import json
from pathlib import Path
from ..session_calendar_engine.config import ALIASES
from ..contract_spec_engine.spec_registry import load
SOURCE='https://www.cmegroup.com/trading-hours'
WINDOWS=[('New Year','2025-12-31','2026-01-02'),('MLK','2026-01-18','2026-01-20'),('Presidents','2026-02-15','2026-02-17'),('Good Friday','2026-04-02','2026-04-04'),('Memorial','2026-05-24','2026-05-26'),('Juneteenth','2026-06-18','2026-06-19'),('Independence','2026-07-03','2026-07-05'),('Labor','2026-09-06','2026-09-08'),('Thanksgiving','2026-11-26','2026-11-28')]
def registry():
    specs=load()
    return {a:dict(source=SOURCE,reviewed='2026-12-12',regular_hours='UNVERIFIED_HISTORICAL',holiday_windows=[dict(name=n,start=s,end_inclusive=e,exact_hours=None,early_close=None) for n,s,e in WINDOWS],christmas_2025='UNVERIFIED',specification=specs[a.split('.')[0]],oi=dict(reference_convention=None,publication_deadline=None),settlement=dict(reference_convention=None,publication_deadline=None),historical_certified=False) for a in ALIASES}
def gates(regression,indicator_checks):
    return dict(regression=bool(regression),indicator_replay=bool(indicator_checks),historical_regular_hours=False,holiday_hours=False,spec_effective_dates=False,oi_reporting=False,settlement_reporting=False,gap_evidence=False,boundary_evidence=False,production_indicator_equivalence=False)
