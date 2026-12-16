
import json
import time
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]

ANALYSIS_DIR = ROOT / "data/live/analysis"
OUTPUT_DIR = ROOT / "data/live/summaries"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SYMBOLS = ["SPY", "QQQ", "DIA", "NVDA", "AAPL", "TSLA"]

NAMES = {
    "SPY": "S&P 500 ETF",
    "QQQ": "Nasdaq-100 ETF",
    "DIA": "Dow Jones ETF",
    "NVDA": "NVIDIA",
    "AAPL": "Apple",
    "TSLA": "Tesla"
}

SUMMARY_INTERVAL = 300
MAX_DATA_AGE = 180

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TradingEdge.Summary")


def load_analysis():
    current = []
    unavailable = []

    now = datetime.now(timezone.utc)

    for symbol in SYMBOLS:
        path = ANALYSIS_DIR / f"{symbol}_latest.json"

        if not path.exists():
            unavailable.append({
                "symbol": symbol,
                "reason": "MISSING"
            })
            continue

        try:
            data = json.loads(
                path.read_text(encoding="utf-8")
            )

            timestamp = datetime.fromisoformat(
                data["timestamp"].replace("Z", "+00:00")
            )

            candle_end = timestamp + timedelta(minutes=1)

            age = (now - candle_end).total_seconds()

            if not 0 <= age <= MAX_DATA_AGE:
                unavailable.append({
                    "symbol": symbol,
                    "reason": "STALE_OR_INVALID_TIMESTAMP"
                })
                continue

            if data.get("price") is None:
                unavailable.append({
                    "symbol": symbol,
                    "reason": "MISSING_PRICE"
                })
                continue

            data["age_seconds"] = round(age, 2)
            current.append(data)

        except (OSError, ValueError, KeyError, TypeError):
            unavailable.append({
                "symbol": symbol,
                "reason": "INVALID_DATA"
            })

    return current, unavailable


def analyze_symbol(data):
    price = data.get("price")
    rsi = data.get("rsi")
    vwap = data.get("session_vwap")
    support = data.get("support")
    resistance = data.get("resistance")
    relative_volume = data.get("relative_volume")

    signals = []

    if rsi is not None:
        if rsi >= 70:
            signals.append("RSI_OVERBOUGHT")
        elif rsi <= 30:
            signals.append("RSI_OVERSOLD")

    if vwap is not None:
        if price > vwap:
            signals.append("ABOVE_VWAP")
        elif price < vwap:
            signals.append("BELOW_VWAP")

    if resistance is not None and price > resistance:
        signals.append("ABOVE_RESISTANCE")

    if support is not None and price < support:
        signals.append("BELOW_SUPPORT")

    if relative_volume is not None:
        if relative_volume >= 2:
            signals.append("HIGH_RELATIVE_VOLUME")

    return {
        "symbol": data["symbol"],
        "name": NAMES[data["symbol"]],
        "timestamp": data["timestamp"],
        "price": price,
        "trend": data.get("trend"),
        "rsi": rsi,
        "vwap": vwap,
        "support": support,
        "resistance": resistance,
        "relative_volume": relative_volume,
        "signals": signals
    }


def generate_summary():
    current, unavailable = load_analysis()

    stocks = [
        analyze_symbol(item)
        for item in current
    ]

    bullish = sum(
        item["trend"] == "BULLISH"
        for item in stocks
    )

    bearish = sum(
        item["trend"] == "BEARISH"
        for item in stocks
    )

    sideways = sum(
        item["trend"] == "SIDEWAYS"
        for item in stocks
    )

    classified = bullish + bearish + sideways

    if classified == 0:
        sentiment = "INSUFFICIENT_DATA"
    elif bullish > classified / 2:
        sentiment = "BULLISH"
    elif bearish > classified / 2:
        sentiment = "BEARISH"
    else:
        sentiment = "MIXED"

    alerts = []

    for stock in stocks:
        for signal in stock["signals"]:
            if signal in [
                "RSI_OVERBOUGHT",
                "RSI_OVERSOLD",
                "ABOVE_RESISTANCE",
                "BELOW_SUPPORT",
                "HIGH_RELATIVE_VOLUME"
            ]:
                alerts.append({
                    "symbol": stock["symbol"],
                    "price": stock["price"],
                    "signal": signal
                })

    return {
        "channel": "Trading Edge",
        "market": "US",
        "feed": "iex",
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "sentiment_scope": "TRACKED_WATCHLIST",
        "sentiment": sentiment,
        "symbols_available": len(stocks),
        "symbols_expected": len(SYMBOLS),
        "bullish": bullish,
        "bearish": bearish,
        "sideways": sideways,
        "stocks": stocks,
        "alerts": alerts,
        "unavailable": unavailable
    }


def save_summary(summary):
    content = json.dumps(
        summary,
        indent=2,
        ensure_ascii=False,
        allow_nan=False
    )

    latest = OUTPUT_DIR / "us_market_latest.json"
    temporary = latest.with_suffix(".tmp")

    temporary.write_text(content, encoding="utf-8")
    temporary.replace(latest)

    date = datetime.now(timezone.utc).strftime("%Y%m%d")

    archive = OUTPUT_DIR / f"us_summary_{date}.jsonl"

    with archive.open("a", encoding="utf-8") as file:
        file.write(
            json.dumps(summary, allow_nan=False) + "\n"
        )


def main():
    logger.info("Trading Edge Market Summary Engine started")

    try:
        while True:
            summary = generate_summary()
            save_summary(summary)

            logger.info(
                "Watchlist: %s | Bullish: %s | "
                "Bearish: %s | Sideways: %s | "
                "Available: %s/%s | Alerts: %s",
                summary["sentiment"],
                summary["bullish"],
                summary["bearish"],
                summary["sideways"],
                summary["symbols_available"],
                summary["symbols_expected"],
                len(summary["alerts"])
            )

            time.sleep(SUMMARY_INTERVAL)

    except KeyboardInterrupt:
        logger.info("Market summary engine stopped")


if __name__ == "__main__":
    main()
