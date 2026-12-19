from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "database" / "stockscanner.db"
RAW_DIR = PROJECT_ROOT / "stocks_data"
INDICATORS_DIR = PROJECT_ROOT / "data" / "indicators"
FORECASTS_DIR = PROJECT_ROOT / "data" / "forecasts"
PRODUCTION_ZONES_DIR = PROJECT_ROOT / "data" / "production_structure" / "zones"
FIBONACCI_DIR = PROJECT_ROOT / "data" / "production_structure" / "fibonacci"
OPTIONS_DIR = PROJECT_ROOT / "data" / "options"
REPORTS_DIR = PROJECT_ROOT / "reports"
TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1w"]
DEFAULT_SYMBOLS = ["AAPL", "MSFT", "NVDA"]
