"""Lossless compact bundles; full expansion; explicitly lossy summary mode.

Compact streams retain every logical comparison with exact V1 fields. Order
is not V1's old pair-major order; expansion is a lossless event multiset.
"""
import argparse
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from ..indicator_numerical_certification_engine_v1.audit import encode
MODES=('full','compact','summary')

def expand_event(event):
    if event.get('kind')!='numerical_bundle':
        yield event
        return
    for p,q in event['contexts']:
        for f in event['fields']:
            common={**event['row'],'kind':'numerical_mismatch','policy':p,'profile':q,'field':f['field'],**f.get('adjudication',{})}
            for comparison in f['comparisons']:
                yield {**common,**comparison}

class Exporter:
    def __init__(self,write,mode='compact'):
        if mode not in MODES:raise ValueError('invalid export mode')
        self.write=write;self.mode=mode;self.stats=Counter()
    def __call__(self,event):
        if event['kind']!='numerical_bundle':
            self.stats['logical_records']+=1;self.stats['physical_records']+=1;self.write(encode(event)+'\n');return
        count=len(event['contexts'])*sum(len(f['comparisons']) for f in event['fields'])
        self.stats['logical_records']+=count;self.stats['numerical_logical_records']+=count
        if self.mode=='summary':
            # Keep all stable discrepancies and non-BB mismatches, original ES
            # records and prefix/strategy errors. Only known legacy BB detail omitted.
            fs=[]
            for f in event['fields']:
                comps=[c for c in f['comparisons'] if not (f['field'] in ('bb_middle','bb_upper','bb_lower') and c['left_method']=='pandas')]
                if comps:fs.append({**f,'comparisons':comps})
            kept=len(event['contexts'])*sum(len(f['comparisons']) for f in fs)
            self.stats['omitted_legacy_bb_logical_records']+=count-kept
            if not fs:return
            event={**event,'fields':fs}
        if self.mode=='full':
            for e in expand_event(event):
                self.stats['physical_records']+=1;self.write(encode(e)+'\n')
        else:
            self.stats['physical_records']+=1;self.write(encode(event)+'\n')

def expand_file(src,dst):
    if Path(src).resolve()==Path(dst).resolve():raise ValueError('destination must differ')
    n=0
    with gzip.open(src,'rt',encoding='utf8') as f,Path(dst).open('xb') as stream,gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0) as gz,io.TextIOWrapper(gz,encoding='utf8') as out:
        for line in f:
            for e in expand_event(json.loads(line)):
                out.write(encode(e)+'\n');n+=1
    return n

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Expand compact gzip into V1-style JSONL gzip. Summary omissions cannot be restored.')
    p.add_argument('source');p.add_argument('destination');a=p.parse_args()
    print('Expanded records:',expand_file(a.source,a.destination))
