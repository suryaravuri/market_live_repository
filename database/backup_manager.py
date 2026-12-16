import subprocess
from datetime import datetime, timezone
from uuid import uuid4
from .config import ROOT, settings
CONTAINER='trading-edge-postgres'
def run(*args):
    return subprocess.run(['docker','exec',CONTAINER,*args],check=True)
def backup():
    c=settings(); folder=ROOT/'backups/postgres'; folder.mkdir(parents=True,exist_ok=True)
    name='trading_edge_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid4().hex[:8]+'.dump'
    path=folder/name; remote='/tmp/'+name
    try:
        run('pg_dump','-U',c['user'],'-d',c['dbname'],'-Fc','-f',remote)
        run('pg_restore','--list',remote)
        subprocess.run(['docker','cp',CONTAINER+':'+remote,str(path)],check=True)
    finally: run('rm','-f',remote)
    print('Backup:',path); return path
def restore_test(path):
    c=settings(); name='te_restore_'+uuid4().hex[:16]; remote='/tmp/'+name+'.dump'
    created=False
    try:
        subprocess.run(['docker','cp',str(path),CONTAINER+':'+remote],check=True)
        run('createdb','-U',c['user'],name); created=True
        run('pg_restore','-U',c['user'],'-d',name,'--exit-on-error',remote)
        run('psql','-X','-v','ON_ERROR_STOP=1','-U',c['user'],'-d',name,'-c',"SELECT 'candles',count(*) FROM futures.candles UNION ALL SELECT 'contract_definitions',count(*) FROM futures.contract_definitions UNION ALL SELECT 'statistics_events',count(*) FROM futures.statistics_events UNION ALL SELECT 'history_download_batches',count(*) FROM futures.history_download_batches UNION ALL SELECT 'metadata_download_batches',count(*) FROM futures.metadata_download_batches")
        print('Restore completed; review printed counts')
    finally:
        if created: run('dropdb','-U',c['user'],name)
        run('rm','-f',remote)
