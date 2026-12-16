"""Trading Edge finite historical workflow. No paid requests by default."""
import argparse
import importlib.util
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'data/live/futures/futures.db'
MODULE = 'live_market.futures.historical_metadata_manager'

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pipeline', choices=['futures-history'], default='futures-history')
    p.add_argument('--execute', action='store_true', help='Allow metadata requests within $1 estimated cumulative budget')
    a = p.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    logs = ROOT / 'logs/pipelines'; logs.mkdir(parents=True, exist_ok=True)
    with (logs / f'futures-history-{stamp}.log').open('w', encoding='utf-8') as log:
        def say(msg):
            print(msg, flush=True); log.write(str(msg)+'\n'); log.flush()
        def run(*args):
            say('RUN: ' + ' '.join(args))
            with subprocess.Popen([sys.executable, '-u', *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env={**__import__('os').environ, 'PYTHONIOENCODING':'utf-8'}) as proc:
                for line in proc.stdout: say(line.rstrip())
                if proc.wait(): raise RuntimeError(f'Child failed: {args[0]} ({proc.returncode})')
        def validate():
            with sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True) as c:
                if c.execute('PRAGMA integrity_check').fetchall() != [('ok',)]: raise RuntimeError('Integrity check failed')
                n, aliases = c.execute('SELECT COUNT(*), COUNT(DISTINCT alias) FROM candles').fetchone()
                if n != 5465227 or aliases != 16: raise RuntimeError(f'Unexpected historical baseline: {n}, {aliases}')
                say(f'Integrity OK; candles={n}; aliases={aliases}')
                return c.execute('''WITH k AS (SELECT alias,publisher_id,instrument_id,MIN(ts) first_ts FROM candles GROUP BY alias,publisher_id,instrument_id) SELECT COUNT(*), SUM(EXISTS(SELECT 1 FROM contract_definitions d WHERE d.publisher_id=k.publisher_id AND d.instrument_id=k.instrument_id)), SUM(EXISTS(SELECT 1 FROM contract_definitions d WHERE d.publisher_id=k.publisher_id AND d.instrument_id=k.instrument_id AND julianday(d.ts_recv)<=julianday(k.first_ts) AND julianday(d.ts_event)<=julianday(k.first_ts))) FROM k''').fetchone()
        start = time.monotonic()
        try:
            if not DB.is_file(): raise RuntimeError('Database missing')
            for mod in (MODULE,'databento','dotenv','pandas'):
                if importlib.util.find_spec(mod) is None: raise RuntimeError(f'Missing module: {mod}')
            from dotenv import load_dotenv
            import os
            load_dotenv(ROOT / '.env')
            if not os.getenv('DATABENTO_API_KEY'): raise RuntimeError('Missing Databento API key')
            say(f'Free disk bytes: {shutil.disk_usage(DB.parent).free}')
            say(f'Initial metadata coverage (total, available, PIT): {validate()}')
            if a.execute:
                size = DB.stat().st_size + (DB.parent / (DB.name+'-wal')).stat().st_size if (DB.parent / (DB.name+'-wal')).exists() else DB.stat().st_size
                if shutil.disk_usage(DB.parent).free < 2*size + 1024**3: raise RuntimeError('Insufficient backup headroom')
                backup = DB.with_name(f'futures_backup_{stamp}.db')
                with sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True) as src, sqlite3.connect(backup) as dst:
                    src.backup(dst)
                    if dst.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]: raise RuntimeError('Backup integrity failed')
                say(f'Backup verified: {backup}')
            args = ('-m',MODULE,'--start','2025-11-01','--end','2026-12-05','--max-cost','1','--db',str(DB))
            run(*args)
            if a.execute:
                run(*args,'--execute')
                total, available, pit = validate()
                say(f'Final metadata coverage: total={total}, available={available}, PIT={pit}')
                if total != 116 or available != total or pit != total: raise RuntimeError('Metadata coverage incomplete; targeted recovery required')
                say('PASS: initial metadata coverage gate; rollover audit still required')
            else: say('PASS: estimate only; no paid data requests or backup')
            return 0
        except Exception as exc:
            say(f'STOP: {exc}'); return 1
        finally:
            say(f'Elapsed seconds: {time.monotonic()-start:.1f}; log: {log.name}')

if __name__ == '__main__':
    sys.exit(main())
