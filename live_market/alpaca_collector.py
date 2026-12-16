
import os
import json
import time
import logging
from pathlib import Path
from datetime import datetime, timezone

import websocket
from dotenv import load_dotenv

load_dotenv(".env", override=True)

API_KEY = os.getenv("ALPACA_API_KEY")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")
FEED = os.getenv("ALPACA_FEED", "iex")

from live_market.watchlist import US_SYMBOLS as SYMBOLS

URL = f"wss://stream.data.alpaca.markets/v2/{FEED}"

OUTPUT_DIR = Path("data/live/events")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TradingEdge")

if not API_KEY or not SECRET_KEY:
    raise RuntimeError("Alpaca credentials are missing")

def save_event(event):
    now = datetime.now(timezone.utc)
    filename = OUTPUT_DIR / f"alpaca_{now:%Y%m%d}.jsonl"

    with filename.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event) + "\n")


def on_open(ws):
    logger.info("Connected to Alpaca WebSocket")

    ws.send(json.dumps({
        "action": "auth",
        "key": API_KEY,
        "secret": SECRET_KEY
    }))


def on_message(ws, message):
    messages = json.loads(message)

    for item in messages:
        event_type = item.get("T")

        if event_type == "success":
            logger.info(item.get("msg"))

            if item.get("msg") == "authenticated":
                ws.send(json.dumps({
                    "action": "subscribe",
                    "bars": SYMBOLS
                }))

        elif event_type == "subscription":
            logger.info("Subscriptions: %s", item)

        elif event_type == "b":
            event = {
                "provider": "ALPACA",
                "market": "US",
                "feed": FEED,
                "symbol": item.get("S"),
                "event_type": {
                    "t": "trade",
                    "q": "quote",
                    "b": "bar"
                }[event_type],
                "timestamp": item.get("t"),
                "received_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "price": (
                    item.get("p") if event_type == "t"
                    else item.get("c") if event_type == "b"
                    else None
                ),
                "bid": item.get("bp"),
                "ask": item.get("ap"),
                "volume": item.get("v", item.get("s")),
                "raw": item,
                "open": item.get("o") if event_type == "b" else None,
                "high": item.get("h") if event_type == "b" else None,
                "low": item.get("l") if event_type == "b" else None,
                "close": item.get("c") if event_type == "b" else None,
                "vwap": item.get("vw") if event_type == "b" else None,
                "trade_count": item.get("n") if event_type == "b" else None,
            }

            save_event(event)

            if event_type == "t":
                logger.info(
                    "%s | Trade: %s | Size: %s",
                    event["symbol"],
                    event["price"],
                    event["volume"]
                )

        elif event_type == "error":
            logger.error("Alpaca error: %s", item)

            if item.get("code") in (402, 403, 405, 406, 409):
                ws.fatal_error = True
                ws.close()


def on_error(ws, error):
    logger.error("WebSocket error: %s", error)


def on_close(ws, status, message):
    logger.warning(
        "Disconnected: %s %s", status, message
    )


def main():
    logger.info("Starting Trading Edge US Live Market")
    logger.info("Feed: %s", FEED)
    logger.info("Symbols (%s): %s", len(SYMBOLS), SYMBOLS)
    logger.info("Mode: minute bars only")

    try:
        while True:
            ws = websocket.WebSocketApp(
                URL,
                on_open=on_open,
                on_message=on_message,
                on_error=on_error,
                on_close=on_close
            )

            ws.fatal_error = False

            ws.run_forever(
                ping_interval=30,
                ping_timeout=10
            )

            if ws.fatal_error:
                logger.error(
                    "Check credentials or feed permissions."
                )
                break

            if not ws.keep_running:
                # A closed connection may be retried.
                pass

            logger.info("Reconnecting in 10 seconds...")
            time.sleep(10)

    except KeyboardInterrupt:
        logger.info("Trading Edge collector stopped")


if __name__ == "__main__":
    main()
