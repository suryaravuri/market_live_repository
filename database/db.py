import sqlite3
from contextlib import contextmanager
from pathlib import Path
from config.settings import DB_PATH
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS securities (
 security_id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL UNIQUE,
 company_name TEXT, exchange TEXT, security_type TEXT DEFAULT 'COMMON_STOCK',
 is_active INTEGER NOT NULL DEFAULT 1, date_added TEXT DEFAULT CURRENT_TIMESTAMP,
 last_updated TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS scanner_watchlist (
 watchlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
 security_id INTEGER NOT NULL UNIQUE REFERENCES securities(security_id),
 scan_enabled INTEGER NOT NULL DEFAULT 1, added_date TEXT DEFAULT CURRENT_TIMESTAMP, notes TEXT
);
CREATE TABLE IF NOT EXISTS provider_security_mappings (
 mapping_id INTEGER PRIMARY KEY AUTOINCREMENT,
 security_id INTEGER NOT NULL REFERENCES securities(security_id),
 provider TEXT NOT NULL, provider_symbol TEXT NOT NULL, provider_asset_id TEXT,
 status TEXT, last_verified TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(provider,provider_symbol)
);
CREATE TABLE IF NOT EXISTS provider_data_status (
 status_id INTEGER PRIMARY KEY AUTOINCREMENT,
 security_id INTEGER NOT NULL REFERENCES securities(security_id),
 provider TEXT NOT NULL, timeframe TEXT NOT NULL, available_from TEXT, available_to TEXT,
 last_checked TEXT DEFAULT CURRENT_TIMESTAMP, status TEXT, last_error TEXT,
 UNIQUE(security_id,provider,timeframe)
);
CREATE TABLE IF NOT EXISTS data_download_history (
 download_id INTEGER PRIMARY KEY AUTOINCREMENT,
 security_id INTEGER REFERENCES securities(security_id), provider TEXT, timeframe TEXT,
 start_date TEXT, end_date TEXT, downloaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
 candle_count INTEGER, status TEXT, file_path TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS scanner_runs (
 run_id INTEGER PRIMARY KEY AUTOINCREMENT, start_time TEXT DEFAULT CURRENT_TIMESTAMP,
 end_time TEXT, run_type TEXT, securities_processed INTEGER DEFAULT 0,
 status TEXT DEFAULT 'RUNNING', error_summary TEXT
);
CREATE TABLE IF NOT EXISTS stock_trend_history (
 trend_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER REFERENCES scanner_runs(run_id),
 security_id INTEGER NOT NULL REFERENCES securities(security_id), timeframe TEXT,
 trend_direction TEXT, trend_strength TEXT, tas REAL, calculated_at TEXT DEFAULT CURRENT_TIMESTAMP,
 model_version TEXT
);
CREATE TABLE IF NOT EXISTS price_target_forecasts (
 forecast_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER REFERENCES scanner_runs(run_id),
 security_id INTEGER NOT NULL REFERENCES securities(security_id),
 target_direction TEXT, target_method TEXT, reference_price REAL, target_price REAL,
 horizon_days INTEGER, probability REAL, expected_days REAL, model_version TEXT,
 calculated_at TEXT DEFAULT CURRENT_TIMESTAMP, probability_type TEXT
);
CREATE TABLE IF NOT EXISTS forecast_outcomes (
 outcome_id INTEGER PRIMARY KEY AUTOINCREMENT, forecast_id INTEGER NOT NULL REFERENCES price_target_forecasts(forecast_id),
 target_reached INTEGER, actual_days_to_target REAL, opposing_level_reached INTEGER,
 evaluation_date TEXT, outcome_status TEXT
);
CREATE TABLE IF NOT EXISTS options_analysis_history (
 analysis_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER REFERENCES scanner_runs(run_id),
 security_id INTEGER NOT NULL REFERENCES securities(security_id), provider TEXT,
 strategy_type TEXT, underlying_price REAL, expiration TEXT, strike REAL, option_symbol TEXT,
 bid REAL, ask REAL, last REAL, volume INTEGER, open_interest INTEGER, implied_volatility REAL,
 delta REAL, gamma REAL, theta REAL, vega REAL, breakeven REAL, max_profit REAL, max_loss REAL,
 risk_reward REAL, quote_timestamp TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 analysis_status TEXT
);
CREATE TABLE IF NOT EXISTS options_analysis_latest (
 security_id INTEGER NOT NULL REFERENCES securities(security_id), strategy_type TEXT NOT NULL,
 analysis_id INTEGER NOT NULL REFERENCES options_analysis_history(analysis_id),
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(security_id,strategy_type)
);
CREATE TABLE IF NOT EXISTS options_analysis_legs (
 leg_id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id INTEGER NOT NULL REFERENCES options_analysis_history(analysis_id),
 leg_number INTEGER, option_symbol TEXT, side TEXT, quantity INTEGER, strike REAL, expiration TEXT
);
"""
@contextmanager
def connect(db_path=DB_PATH):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    con=sqlite3.connect(db_path); con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
def initialize(db_path=DB_PATH):
    with connect(db_path) as con: con.executescript(SCHEMA)
def seed_demo_symbols(symbols=("AAPL","MSFT","NVDA"), db_path=DB_PATH):
    initialize(db_path)
    with connect(db_path) as con:
        for symbol in symbols:
            con.execute("INSERT OR IGNORE INTO securities(symbol) VALUES(?)",(symbol.upper(),))
            row=con.execute("SELECT security_id FROM securities WHERE symbol=?",(symbol.upper(),)).fetchone()
            con.execute("INSERT OR IGNORE INTO scanner_watchlist(security_id,scan_enabled,notes) VALUES(?,1,'Initial demo watchlist')",(row["security_id"],))
def enabled_securities(db_path=DB_PATH):
    with connect(db_path) as con:
        return [r["symbol"] for r in con.execute("SELECT s.symbol FROM securities s JOIN scanner_watchlist w ON s.security_id=w.security_id WHERE s.is_active=1 AND w.scan_enabled=1 ORDER BY s.symbol")]
