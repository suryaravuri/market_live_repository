"""Compare V1.1 historical output against authentic supplied V1 ES baseline."""
from pathlib import Path
import gzip,json,hashlib
ROOT=Path(__file__).with_name('evidence')

def baseline():
    provenance=json.loads((ROOT/'provenance.json').read_text(encoding='utf8'))
    data=gzip.decompress((ROOT/'es_v1_baseline.json.gz').read_bytes())
    if hashlib.sha256(data).hexdigest()!=provenance['member_sha256']:raise ValueError('V1 baseline hash mismatch')
    return json.loads(data),provenance

def regression(old,new,strict_config=True):
    """All V1 numerical counters, maxima, fingerprints and ES evidence identical.
    Only prefix failure count may improve; new empty-prefix accounting is separate."""
    keys=('dataset_id','step','tolerance','pandas','numpy','evidence','inherited_evidence')
    incompatible=[k for k in keys if old.get('config',{}).get(k)!=new.get('config',{}).get(k)]
    if old.get('input_sha256')!=new.get('input_sha256'):incompatible.append('input_sha256')
    if strict_config and incompatible:return dict(status='NOT_COMPARABLE',incompatible=incompatible,passed=False)
    checks={}
    for k in ('maximum_errors','fingerprints','no_finite_comparisons','es_saved_cases'):
        checks[k]=old[k]==new[k]
    excluded={'prefix/failures','prefix/empty_equal'}
    a={k:v for k,v in old['counts'].items() if k not in excluded}
    b={k:v for k,v in new['counts'].items() if k not in excluded}
    checks['counts']=a==b
    a={k:v for k,v in old['numerical_checks'].items() if k!='prefix_failures'}
    b={k:v for k,v in new['numerical_checks'].items() if k!='prefix_failures'}
    checks['numerical_checks']=a==b
    old_fail=old['numerical_checks']['prefix_failures'];new_fail=new['numerical_checks']['prefix_failures']
    checks['prefix_not_regressed']=new_fail<=old_fail
    passed=all(checks.values())
    return dict(status='MATCH' if passed else 'MISMATCH',passed=passed,checks=checks,old_prefix_failures=old_fail,new_prefix_failures=new_fail,new_empty_prefix_equal=new['counts'].get('prefix/empty_equal',0))
