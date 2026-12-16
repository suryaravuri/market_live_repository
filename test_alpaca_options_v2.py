
import os
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv(".env", override=True)

HEADERS = {
    "APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"),
    "APCA-API-SECRET-KEY": os.getenv("ALPACA_SECRET_KEY")
}

BASE_URL = "https://data.alpaca.markets"
SYMBOL = "SPY"

today = datetime.now(
    ZoneInfo("America/New_York")
).date()

start = today + timedelta(days=1)
end = today + timedelta(days=14)

# Retrieve underlying price
response = requests.get(
    f"{BASE_URL}/v2/stocks/{SYMBOL}/snapshot",
    headers=HEADERS,
    params={"feed": "iex"},
    timeout=30
)

response.raise_for_status()

stock = response.json()
trade = stock.get("latestTrade") or {}
price = trade.get("p")

if not price:
    raise RuntimeError("Underlying price unavailable")

print("Underlying:", SYMBOL)
print("Underlying price:", price)
print("Price timestamp:", trade.get("t"))
print("Expiry from:", start)
print("Expiry to:", end)

for option_type in ["call", "put"]:

    params = {
        "feed": "indicative",
        "limit": 10,
        "type": option_type,
        "expiration_date_gte": start.isoformat(),
        "expiration_date_lte": end.isoformat(),
        "strike_price_gte": round(price * 0.98, 2),
        "strike_price_lte": round(price * 1.02, 2)
    }

    response = requests.get(
        f"{BASE_URL}/v1beta1/options/snapshots/{SYMBOL}",
        headers=HEADERS,
        params=params,
        timeout=30
    )

    print("\n============================")
    print("Option type:", option_type.upper())
    print("HTTP Status:", response.status_code)

    if response.status_code != 200:
        print(response.text)
        continue

    data = response.json()
    snapshots = data.get("snapshots") or {}

    print("Contracts:", len(snapshots))
    print("More pages:", bool(data.get("next_page_token")))

    for contract, details in snapshots.items():

        quote = details.get("latestQuote") or {}
        trade = details.get("latestTrade") or {}
        greeks = details.get("greeks") or {}

        bid = quote.get("bp")
        ask = quote.get("ap")

        midpoint = None
        spread = None

        if bid is not None and ask is not None:
            if 0 <= bid <= ask:
                midpoint = round((bid + ask) / 2, 4)
                spread = round(ask - bid, 4)

        print("\nContract:", contract)
        print("Bid:", bid)
        print("Ask:", ask)
        print("Midpoint:", midpoint)
        print("Spread:", spread)
        print("Quote time:", quote.get("t"))
        print("LTP:", trade.get("p"))
        print("Trade time:", trade.get("t"))
        print("IV:", details.get("impliedVolatility"))
        print("Delta:", greeks.get("delta"))
        print("Gamma:", greeks.get("gamma"))
        print("Theta:", greeks.get("theta"))
        print("Vega:", greeks.get("vega"))
