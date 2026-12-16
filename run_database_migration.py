"""Read-only SQLite snapshot to PostgreSQL, atomic initial migration."""
import argparse
import sqlite3
import time
from pathlib import Path

TABLES = ('candles', 'contract_definitions', 'statistics_events',
          'history_download_batches', 'metadata_download_batches')
ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true', help='Create and populate futures schema')
    args = parser.parse_args()
    import psycopg
    from psycopg import sql
    from dotenv import dotenv_values
    cfg = dotenv_values(ROOT / '.env')
    path = ROOT / 'data/live/futures/futures.db'
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as src:
        src.execute('PRAGMA query_only=ON')
        src.execute('BEGIN')
        if src.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('SQLite integrity check failed')
        with psycopg.connect(host=cfg['POSTGRES_HOST'], port=cfg['POSTGRES_PORT'],
                              dbname=cfg['POSTGRES_DB'], user=cfg['POSTGRES_USER'],
                              password=cfg['POSTGRES_PASSWORD'], connect_timeout=10) as dst:
            dst.execute('SELECT pg_advisory_xact_lock(107602)')
            exists = dst.execute("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='futures')").fetchone()[0]
            if exists:
                raise RuntimeError('futures schema already exists; refusing to overwrite or append')
            plans = []
            for table in TABLES:
                info = src.execute(f'PRAGMA table_info("{table}")').fetchall()
                if not info:
                    raise RuntimeError(f'Missing source table: {table}')
                count = src.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                plans.append((table, info, count))
                print(f'{table}: {count:,}', flush=True)
            if not args.execute:
                print('Preflight passed; no PostgreSQL data written. Use --execute to migrate.')
                return
            dst.execute('CREATE SCHEMA futures')
            for table, info, count in plans:
                started = time.monotonic()
                ident = sql.Identifier('futures', table)
                cols = [r[1] for r in info]
                # SQLite is dynamically typed: preserve unexpected storage classes by failing, not coercing silently.
                types = {'INTEGER':'BIGINT', 'REAL':'DOUBLE PRECISION', 'TEXT':'TEXT', 'BLOB':'BYTEA'}
                definitions = []
                for _, name, typ, notnull, default, pk in info:
                    if typ.upper() not in types:
                        raise RuntimeError(f'Unsupported declared type {table}.{name}: {typ}')
                    definitions.append(sql.SQL('{} {}{}').format(sql.Identifier(name), sql.SQL(types[typ.upper()]), sql.SQL(' NOT NULL' if notnull or pk else '')))
                keys = [r[1] for r in sorted(info, key=lambda r:r[5]) if r[5]]
                dst.execute(sql.SQL('CREATE TABLE {} ({})').format(ident, sql.SQL(', ').join(definitions)))
                cursor = src.execute(f'SELECT * FROM "{table}"')
                copied = 0
                with dst.cursor() as cur:
                    with cur.copy(sql.SQL('COPY {} ({}) FROM STDIN').format(ident, sql.SQL(', ').join(map(sql.Identifier, cols)))) as cp:
                        while rows := cursor.fetchmany(10000):
                            for row in rows:
                                for value, field in zip(row, info):
                                    typ = field[2].upper()
                                    if value is not None and not isinstance(value, {'INTEGER':int,'REAL':(float,int),'TEXT':str,'BLOB':bytes}[typ]):
                                        raise RuntimeError(f'Unexpected SQLite storage type: {table}.{field[1]}')
                                cp.write_row(row)
                            copied += len(rows)
                            if copied % 100000 == 0 or copied == count:
                                print(f'{table}: {copied:,}/{count:,} ({copied/max(time.monotonic()-started,.001):,.0f} rows/sec)', flush=True)
                if keys:
                    dst.execute(sql.SQL('ALTER TABLE {} ADD PRIMARY KEY ({})').format(ident, sql.SQL(', ').join(map(sql.Identifier, keys))))
                actual = dst.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(ident)).fetchone()[0]
                if actual != count or copied != count:
                    raise RuntimeError(f'Count mismatch: {table}')
                print(f'Validated count: {table} = {actual:,}', flush=True)
            for table in ('contract_definitions','statistics_events'):
                dst.execute(sql.SQL('CREATE INDEX ON {} (publisher_id, instrument_id, ts_recv)').format(sql.Identifier('futures',table)))
            missing = dst.execute('''SELECT count(*) FROM (SELECT DISTINCT publisher_id,instrument_id FROM futures.candles) c WHERE NOT EXISTS (SELECT 1 FROM futures.contract_definitions d WHERE d.publisher_id=c.publisher_id AND d.instrument_id=c.instrument_id)''').fetchone()[0]
            if missing:
                raise RuntimeError(f'Missing contract definitions: {missing}')
            dst.commit()
            print('Migration committed. SQLite preserved. Full value and PIT validation still required.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'STOP: {type(exc).__name__}: {exc}', flush=True)
        raise SystemExit(1)
