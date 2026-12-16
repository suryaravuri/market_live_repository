from ..historical_engine.engine import Definitions

def resolver(conn,identity):
    from ..historical_engine.reader import dictionaries
    rows=list(dictionaries(conn.execute('SELECT * FROM futures.contract_definitions WHERE publisher_id=%s AND instrument_id=%s',identity)))
    return Definitions(rows)
