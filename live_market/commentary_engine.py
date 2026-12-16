
import json
import time
import logging
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]

SUMMARY_FILE = (
    ROOT / "data/live/summaries/us_market_latest.json"
)

OUTPUT_DIR = ROOT / "data/live/commentary"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

POLL_INTERVAL = 5
MAX_SUMMARY_AGE = 360

TELUGU_NAMES = {
    "SPY": "ఎస్ పీ వై",
    "QQQ": "క్యూ క్యూ క్యూ",
    "DIA": "డీ ఐ ఏ",
    "NVDA": "ఎన్విడియా",
    "AAPL": "ఆపిల్",
    "TSLA": "టెస్లా"
}

TELUGU_TRENDS = {
    "BULLISH": "బుల్లిష్",
    "BEARISH": "బేరిష్",
    "SIDEWAYS": "సైడ్‌వేస్",
    "MIXED": "మిశ్రమ",
    "INSUFFICIENT_DATA": "తగిన సమాచారం లేదు"
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TradingEdge.Commentary")


def fmt(value):
    return f"{value:.2f}" if value is not None else "N/A"


def english_commentary(summary):
    if not summary["stocks"]:
        return (
            "Welcome to Trading Edge. "
            "Recent market data is currently unavailable. "
            "We will resume analysis when updated data arrives."
        )

    lines = [
        "Welcome to Trading Edge.",
        "Here is your latest US market watchlist update.",
        (
            f"Among {summary['symbols_available']} available symbols, "
            f"{summary['bullish']} are bullish, "
            f"{summary['bearish']} are bearish, and "
            f"{summary['sideways']} are sideways."
        )
    ]

    for stock in summary["stocks"]:
        text = (
            f"{stock['name']} has a latest candle close of "
            f"{fmt(stock['price'])} dollars. "
            f"The short-term trend is "
            f"{str(stock['trend']).lower()}. "
        )

        if stock.get("rsi") is not None:
            text += f"RSI is {fmt(stock['rsi'])}. "

        if "ABOVE_VWAP" in stock["signals"]:
            text += "Price is above the calculated session VWAP. "
        elif "BELOW_VWAP" in stock["signals"]:
            text += "Price is below the calculated session VWAP. "

        if stock.get("support") is not None:
            text += f"Preliminary support is {fmt(stock['support'])}. "

        if stock.get("resistance") is not None:
            text += f"Resistance is {fmt(stock['resistance'])}. "

        lines.append(text)

    for alert in summary["alerts"]:
        symbol = alert["symbol"]
        signal = alert["signal"]

        if signal == "BELOW_SUPPORT":
            lines.append(
                f"Market alert. {symbol} has closed below "
                "its preliminary support level."
            )

        elif signal == "ABOVE_RESISTANCE":
            lines.append(
                f"Market alert. {symbol} has closed above "
                "its preliminary resistance level."
            )

        elif signal == "HIGH_RELATIVE_VOLUME":
            lines.append(
                f"{symbol} is showing elevated relative volume."
            )

    if summary["unavailable"]:
        lines.append(
            "Some watchlist symbols have unavailable or stale data."
        )

    lines.append(
        "This update is based on Alpaca IEX market data "
        "and is provided for educational purposes."
    )

    return "\n\n".join(lines)


def telugu_commentary(summary):
    if not summary["stocks"]:
        return (
            "ట్రేడింగ్ ఎడ్జ్‌కు స్వాగతం. "
            "ప్రస్తుతం తాజా మార్కెట్ సమాచారం అందుబాటులో లేదు."
        )

    lines = [
        "ట్రేడింగ్ ఎడ్జ్‌కు స్వాగతం.",
        "ఇప్పుడు అమెరికా స్టాక్ మార్కెట్ విశ్లేషణను తెలుసుకుందాం.",
        (
            f"అందుబాటులో ఉన్న {summary['symbols_available']} సింబల్స్‌లో "
            f"{summary['bullish']} బుల్లిష్ ట్రెండ్‌లో, "
            f"{summary['bearish']} బేరిష్ ట్రెండ్‌లో, "
            f"{summary['sideways']} సైడ్‌వేస్ ట్రెండ్‌లో ఉన్నాయి."
        )
    ]

    for stock in summary["stocks"]:
        name = TELUGU_NAMES.get(
            stock["symbol"], stock["symbol"]
        )

        trend = TELUGU_TRENDS.get(
            stock["trend"], "స్పష్టత లేదు"
        )

        text = (
            f"{name} తాజా క్యాండిల్ ముగింపు ధర "
            f"{fmt(stock['price'])} డాలర్లు. "
            f"స్వల్పకాలిక ట్రెండ్ {trend}. "
        )

        if stock.get("rsi") is not None:
            text += (
                f"ఆర్ ఎస్ ఐ విలువ {fmt(stock['rsi'])}. "
            )

        if "ABOVE_VWAP" in stock["signals"]:
            text += "ధర వీ వ్యాప్ స్థాయి పైన ఉంది. "
        elif "BELOW_VWAP" in stock["signals"]:
            text += "ధర వీ వ్యాప్ స్థాయి కింద ఉంది. "

        if stock.get("support") is not None:
            text += (
                f"ప్రాథమిక సపోర్ట్ స్థాయి "
                f"{fmt(stock['support'])}. "
            )

        if stock.get("resistance") is not None:
            text += (
                f"రెసిస్టెన్స్ స్థాయి "
                f"{fmt(stock['resistance'])}. "
            )

        lines.append(text)

    for alert in summary["alerts"]:
        name = TELUGU_NAMES.get(
            alert["symbol"], alert["symbol"]
        )

        if alert["signal"] == "BELOW_SUPPORT":
            lines.append(
                f"మార్కెట్ అలర్ట్. {name} ధర "
                "ప్రాథమిక సపోర్ట్ స్థాయి కింద ముగిసింది."
            )

        elif alert["signal"] == "ABOVE_RESISTANCE":
            lines.append(
                f"మార్కెట్ అలర్ట్. {name} ధర "
                "ప్రాథమిక రెసిస్టెన్స్ స్థాయి పైన ముగిసింది."
            )

        elif alert["signal"] == "HIGH_RELATIVE_VOLUME":
            lines.append(
                f"{name}లో సాపేక్ష ట్రేడింగ్ వాల్యూమ్ ఎక్కువగా ఉంది."
            )

    if summary["unavailable"]:
        lines.append(
            "కొన్ని సింబల్స్‌కు తాజా సమాచారం అందుబాటులో లేదు."
        )

    lines.append(
        "ఈ విశ్లేషణ ఆల్పాకా ఐ ఈ ఎక్స్ డేటా ఆధారంగా "
        "విద్యా ప్రయోజనాల కోసం అందించబడుతోంది."
    )

    return "\n\n".join(lines)


def snapshot_path(summary_id):
    stamp = datetime.fromisoformat(summary_id.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    return ROOT / "data/live/commentary/archive" / f"us_{stamp}.json"


def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def save_commentary(summary):
    payload = {
        "summary_id": summary["generated_at"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "market": "US",
        "english": english_commentary(summary),
        "telugu": telugu_commentary(summary)
    }

    atomic_json(snapshot_path(payload["summary_id"]), payload)
    path = OUTPUT_DIR / "us_commentary_latest.json"
    temp = path.with_suffix(".tmp")

    temp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    temp.replace(path)

    logger.info("English and Telugu commentary generated")


def main():
    last_processed = None

    logger.info("Trading Edge Commentary Engine started")

    try:
        while True:
            try:
                if SUMMARY_FILE.exists():
                    summary = json.loads(
                        SUMMARY_FILE.read_text(encoding="utf-8")
                    )

                    summary_id = summary["generated_at"]

                    timestamp = datetime.fromisoformat(
                        summary_id.replace("Z", "+00:00")
                    )

                    age = (
                        datetime.now(timezone.utc) - timestamp
                    ).total_seconds()

                    if (
                        summary_id != last_processed
                        and 0 <= age <= MAX_SUMMARY_AGE
                    ):
                        save_commentary(summary)
                        last_processed = summary_id

            except Exception as exc:
                logger.error("Commentary error: %s", exc)

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        logger.info("Commentary engine stopped")


if __name__ == "__main__":
    main()
