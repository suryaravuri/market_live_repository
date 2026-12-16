
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone

import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv(".env", override=True)

from live_market.watchlist import US_SYMBOLS as SYMBOLS
FEED = os.getenv("ALPACA_FEED", "iex")

OUTPUT_DIR = Path("data/live/candles")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"),
    "APCA-API-SECRET-KEY": os.getenv("ALPACA_SECRET_KEY")
}

URL = "https://data.alpaca.markets/v2/stocks/bars"


def load_history(symbol, days=10):
    end = datetime.now(timezone.utc).replace(
        second=0, microsecond=0
    )
    start = end - timedelta(days=days)

    params = {
        "symbols": symbol,
        "timeframe": "1Min",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "limit": 10000,
        "adjustment": "raw",
        "feed": FEED,
        "sort": "asc"
    }

    records = []

    while True:
        response = requests.get(
            URL,
            headers=HEADERS,
            params=params,
            timeout=30
        )

        response.raise_for_status()
        payload = response.json()

        records.extend(
            (payload.get("bars") or {}).get(symbol, [])
        )

        token = payload.get("next_page_token")

        if not token:
            break

        params["page_token"] = token

    if not records:
        raise requests.RequestException(f"{symbol}: No historical candles")

    df = pd.DataFrame(records)

    df.rename(columns={
        "t": "timestamp",
        "o": "open",
        "h": "high",
        "l": "low",
        "c": "close",
        "v": "volume",
        "vw": "vwap",
        "n": "trade_count"
    }, inplace=True)

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    df = df[df["timestamp"] < end]

    df = df.drop_duplicates("timestamp")
    df = df.sort_values("timestamp")

    df["symbol"] = symbol
    df["feed"] = FEED

    filename = OUTPUT_DIR / f"{symbol}_1min.csv"
    temp = filename.with_suffix(".csv.tmp")
    df.to_csv(temp, index=False)
    temp.replace(filename)

    print(f"{symbol}: {len(df)} candles saved")
    print(f"  Latest candle: {df['timestamp'].max()}")


def main():
    print("Trading Edge Historical Candle Loader")
    print(f"Feed: {FEED}")

    failed = []
    for symbol in SYMBOLS:
        try:
            load_history(symbol)
        except requests.RequestException as exc:
            print(f"{symbol}: Request failed: {exc}")
            failed.append(symbol)
    if failed:
        raise SystemExit(f"Historical loading failed for: {failed}")

    print("Historical initialization completed")


if __name__ == "__main__":
    main()
