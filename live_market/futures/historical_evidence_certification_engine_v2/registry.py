"""Offline candidate evidence. No self-approved historical intervals."""
import json, hashlib
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).parent

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def utc(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('timezone required')
    return t.astimezone(timezone.utc)

def load():
    manifest=json.loads((ROOT/'manifest.json').read_text())
    for name,h in manifest.items():
        if Path(name).name!=name or digest(ROOT/name)!=h: raise ValueError('evidence hash mismatch: '+name)
    records=json.loads((ROOT/'sources.json').read_text())
    for r in records:
        if not r['url'].startswith(('https://www.cmegroup.com/','https://databento.com/')): raise ValueError('source domain')
        utc(r['reviewed_at'])
        a,b=r['effective_from'],r['effective_to']
        if (a is None)!=(b is None) or (a and utc(a)>=utc(b)): raise ValueError('effective range')
        if r['status']!='CANDIDATE': raise ValueError('unreviewed certification')
    from ..historical_evidence_engine.pipeline import REPO
    inherited=json.loads((REPO/'manifest.json').read_text())
    for name,h in inherited.items():
        if Path(name).name!=name or digest(REPO/name)!=h: raise ValueError('inherited evidence mismatch')
    from ..historical_certification_engine.evidence import registry
    from ..session_continuity_engine.audit import registry as continuity_registry
    return dict(sources=records,hashes=manifest,inherited_hashes=inherited,legacy_requirements=registry(),continuity=continuity_registry(),verified_closure_intervals=[],historical_verified=False)

def covered(record,start,end):
    a,b=record['effective_from'],record['effective_to']
    return bool(a and b and utc(a)<=start<end<=utc(b))

def closure_verified(root,start,end):
    # No approved historical interval artifacts available. Deliberately fail closed.
    return False

def missing_class(status,rollover=False):
    if rollover:return 'ROLLOVER_UNRESOLVED'
    return {'PROVISIONAL_OPEN':'OPEN_NO_TRADE_OR_OMISSION_UNRESOLVED','PROVISIONAL_CLOSED':'CLOSURE_UNVERIFIED','UNKNOWN_SCHEDULE':'SCHEDULE_UNRESOLVED'}.get(status,'SCHEDULE_UNRESOLVED')
