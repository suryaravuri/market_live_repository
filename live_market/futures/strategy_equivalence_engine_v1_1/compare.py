"""Compare V1 and V1.1 historical counters, not just status flags."""
import argparse,json
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('v1',type=Path);p.add_argument('v11',type=Path);a=p.parse_args();x=json.loads(a.v1.read_text());y=json.loads(a.v11.read_text())
    if x['step']!=y['step']:raise ValueError('sampling intervals differ')
    common=sorted(set(x['historical'])&set(y['historical']))
    if not common:raise ValueError('no common instruments')
    failures=[s for s in common if x['historical'][s]!=y['historical'][s]]
    print(json.dumps(dict(compared=common,mismatched=failures,financial_backtest='BLOCKED'),indent=2));return int(bool(failures))
if __name__=='__main__':raise SystemExit(main())
