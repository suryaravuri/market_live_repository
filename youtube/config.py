from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
INDICATORS_DIR = PROJECT_DIR / "data" / "indicators"
ZONES_DIR = PROJECT_DIR / "data" / "support_resistance" / "zones"
OUTPUT_DIR = PROJECT_DIR / "youtube" / "output"
DEFAULT_SYMBOLS = ["AAPL", "MSFT", "NVDA"]
TIMEFRAME_ORDER = ["1w", "1d", "1h", "30m", "15m", "5m"]
LANGUAGES = ["en", "te"]

# Set channel names/URLs only after the channels are created. Empty values are
# intentional placeholders; the script generator does not need YouTube login.
CHANNEL_NAME_EN = ""
CHANNEL_NAME_TE = ""
CHANNEL_URL_EN = ""
CHANNEL_URL_TE = ""

PRODUCTION_ZONES_DIR = PROJECT_DIR / "data" / "production_structure" / "zones"
