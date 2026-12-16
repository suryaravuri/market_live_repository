import argparse, subprocess, sys
from .config import ROOT
from .connection_pool import close_pool
from .health_check import health
from .benchmark import benchmark
from .backup_manager import backup, restore_test
def main():
    p=argparse.ArgumentParser(); g=p.add_mutually_exclusive_group(required=True)
    for flag in ('health','validate','backup','restore-test','benchmark','all'): g.add_argument('--'+flag,action='store_true')
    a=p.parse_args()
    try:
        if a.health or a.all: health()
        if a.validate or a.all: subprocess.run([sys.executable,'-u',str(ROOT/'run_database_validation.py')],cwd=ROOT,check=True)
        if a.benchmark or a.all: benchmark()
        if a.backup or a.all or a.restore_test:
            path=backup()
            if a.all or a.restore_test: restore_test(path)
        print('Pipeline completed')
    finally: close_pool()
if __name__=='__main__': main()
