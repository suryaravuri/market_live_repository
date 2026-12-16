"""Trading Edge local database setup and read-only historical validation."""
import argparse
import importlib.util
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
COMPOSE = ['docker', 'compose', '-f', 'docker-compose.database.yml']
DB = ROOT / 'data/live/futures/futures.db'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true', help='Do not start containers or install packages')
    args = parser.parse_args()
    logs = ROOT / 'logs/pipelines'
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / ('database-setup-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.log')
    with path.open('w', encoding='utf-8') as log:
        def say(msg):
            print(msg, flush=True)
            log.write(str(msg)+'\n'); log.flush()
        def run(cmd, timeout=300):
            say('RUN: ' + ' '.join(cmd))
            result = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', timeout=timeout)
            say(result.stdout.rstrip())
            if result.returncode:
                raise RuntimeError(f'Command failed ({result.returncode}): {cmd[0]}')
        try:
            for name in ('docker-compose.database.yml', '.env'):
                if not (ROOT/name).is_file(): raise RuntimeError(f'Missing {name}')
            if not DB.is_file(): raise RuntimeError('Missing historical SQLite database')
            run(['docker','--version']); run(['docker','compose','version'])
            run(['docker','info','--format','{{.ServerVersion}}'])
            if not args.check_only:
                packages = []
                for module, package in [('dotenv','python-dotenv'),('psycopg','psycopg[binary]'),('psycopg_pool','psycopg-pool')]:
                    if importlib.util.find_spec(module) is None: packages.append(package)
                if packages: run([sys.executable,'-m','pip','install',*packages], 600)
            from dotenv import dotenv_values
            cfg = {**dotenv_values(ROOT/'.env'), **os.environ}
            email = cfg.get('PGADMIN_EMAIL') or ''
            if not email or email.lower().endswith(('.local','.invalid','.test','.localhost','@example.com')):
                raise RuntimeError('Set PGADMIN_EMAIL to your valid email in .env first')
            for key in ('POSTGRES_PASSWORD','PGADMIN_PASSWORD'):
                if not cfg.get(key) or cfg[key].startswith('REPLACE_'): raise RuntimeError(f'Configure {key} in .env')
            if not args.check_only: run(COMPOSE+['up','-d','--wait','--wait-timeout','180'], 900)
            run(COMPOSE+['ps','-a'])
            import psycopg
            with psycopg.connect(host=cfg.get('POSTGRES_HOST','localhost'),port=int(cfg.get('POSTGRES_PORT','5433')),dbname=cfg.get('POSTGRES_DB','trading_edge'),user=cfg.get('POSTGRES_USER','trading_edge'),password=cfg['POSTGRES_PASSWORD'],connect_timeout=10) as conn:
                with conn.cursor() as cur:
                    cur.execute('SELECT current_database(), current_user, version()')
                    say(f'PostgreSQL authenticated: {cur.fetchone()}')
            pgadmin_ok = False
            for _ in range(30):
                try:
                    with urlopen('http://127.0.0.1:5050/', timeout=3) as response:
                        pgadmin_ok = response.status == 200
                    if pgadmin_ok: break
                except OSError: pass
                time.sleep(2)
            say('pgAdmin HTTP: ' + ('PASS' if pgadmin_ok else 'FAILED (optional UI)'))
            with sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True) as conn:
                if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]: raise RuntimeError('SQLite integrity failed')
                say('SQLite integrity: PASS')
                for table, expected in [('candles',5465227),('contract_definitions',5650),('statistics_events',323607)]:
                    n = conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                    say(f'{table}: {n:,} (previous baseline {expected:,})')
                    if n < expected: raise RuntimeError(f'{table} below previous baseline')
                say('Metadata checkpoint statuses:')
                for row in conn.execute('SELECT * FROM metadata_download_batches'):
                    say(row)
            # Audit is deliberately read-only, using the same initial PIT criterion.
            with sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True) as conn:
                total, available, pit = conn.execute('''WITH k AS (SELECT alias,publisher_id,instrument_id,MIN(ts) first_ts FROM candles GROUP BY alias,publisher_id,instrument_id) SELECT COUNT(*), SUM(EXISTS(SELECT 1 FROM contract_definitions d WHERE d.publisher_id=k.publisher_id AND d.instrument_id=k.instrument_id)), SUM(EXISTS(SELECT 1 FROM contract_definitions d WHERE d.publisher_id=k.publisher_id AND d.instrument_id=k.instrument_id AND julianday(d.ts_recv)<=julianday(k.first_ts) AND julianday(d.ts_event)<=julianday(k.first_ts))) FROM k''').fetchone()
                say(f'Initial contract audit: total={total}, available={available}, PIT={pit}')
                if total < 116 or total != available or total != pit: raise RuntimeError('Initial contract coverage failed')
            say('PASS: PostgreSQL connectivity and historical SQLite validation. No migration or paid requests performed.')
            if not pgadmin_ok: say('WARNING: pgAdmin unavailable; inspect docker logs --tail 50 trading-edge-pgadmin')
            return 0
        except (Exception, KeyboardInterrupt) as exc:
            # Avoid logging connection exception details that could contain credentials.
            say(f'STOP: {type(exc).__name__}: {exc if isinstance(exc, RuntimeError) else "See local configuration and service status"}')
            return 1
        finally: say(f'Log: {path}')

if __name__ == '__main__':
    sys.exit(main())
