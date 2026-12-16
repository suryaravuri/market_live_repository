import json
from pathlib import Path

def baseline(): return json.loads(Path(__file__).with_name('baseline.json').read_text(encoding='utf-8'))
def expected(result): return [(e['observed_at'],tuple(e['new_identity'])) for e in result['rollovers']]
