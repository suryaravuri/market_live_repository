from database.db import initialize,seed_demo_symbols,enabled_securities
def test_database_initialization_and_watchlist(tmp_path):
    db=tmp_path/"scanner.db"
    initialize(db); seed_demo_symbols(("AAPL","MSFT"),db)
    assert enabled_securities(db)==["AAPL","MSFT"]
