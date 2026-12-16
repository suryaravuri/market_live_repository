import argparse
from database.db import initialize,connect
def add(symbol,notes=""):
    initialize()
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO securities(symbol) VALUES(?)",(symbol.upper(),))
        sid=con.execute("SELECT security_id FROM securities WHERE symbol=?",(symbol.upper(),)).fetchone()[0]
        con.execute("INSERT INTO scanner_watchlist(security_id,scan_enabled,notes) VALUES(?,1,?) ON CONFLICT(security_id) DO UPDATE SET scan_enabled=1,notes=excluded.notes",(sid,notes))
def set_enabled(symbol,enabled):
    with connect() as con:
        con.execute("UPDATE scanner_watchlist SET scan_enabled=? WHERE security_id=(SELECT security_id FROM securities WHERE symbol=?)",(int(enabled),symbol.upper()))
def main():
    p=argparse.ArgumentParser(); p.add_argument("symbol"); p.add_argument("--disable",action="store_true"); p.add_argument("--notes",default="")
    a=p.parse_args()
    if a.disable: set_enabled(a.symbol,False)
    else: add(a.symbol,a.notes)
if __name__=="__main__": main()
