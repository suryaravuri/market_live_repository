from concurrent.futures import ThreadPoolExecutor
from .connection_pool import get_pool
from .transaction_manager import transaction
from .bulk_writer import copy_rows
from .repositories.candle_repository import CandleRepository
from .repositories.checkpoint_repository import CheckpointRepository
from .repositories.metadata_repository import MetadataRepository
from .sqlite_provider import SQLiteProvider
def health():
    with ThreadPoolExecutor(max_workers=4) as ex:
        def ping(_):
            with transaction() as c: return c.execute('SELECT 1').fetchone()[0]
        if list(ex.map(ping,range(8))) != [1]*8: raise RuntimeError('Pool check failed')
    with get_pool().connection() as c:
        with c.transaction():
            c.execute('CREATE TEMP TABLE te_framework_test (id bigint PRIMARY KEY) ON COMMIT DROP')
            copy_rows(c,None,'te_framework_test',['id'],[(1,),(2,)])
            try:
                with c.transaction():
                    c.execute('INSERT INTO te_framework_test VALUES (3)')
                    raise ValueError('rollback test')
            except ValueError: pass
            if c.execute('SELECT count(*) FROM te_framework_test').fetchone()[0]!=2: raise RuntimeError('Rollback failed')
    rows=CandleRepository().latest('ES.c.0',10)
    if not rows: raise RuntimeError('No candles')
    if not MetadataRepository().definitions(rows[0][2],rows[0][3]): raise RuntimeError('No definitions')
    cp=CheckpointRepository()
    print('Checkpoint counts:',len(cp.history()),len(cp.metadata()))
    print('SQLite:',SQLiteProvider().fetch('SELECT 1'))
    print('PASS pool, temporary COPY, savepoint rollback, repository reads')
