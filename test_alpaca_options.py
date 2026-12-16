
import os
import requests
from dotenv import load_dotenv

load_dotenv(".env", override=True)

headers = {
    "APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"),
    "APCA-API-SECRET-KEY": os.getenv("ALPACA_SECRET_KEY")
}

if not all(headers.values()):
    raise RuntimeError("Alpaca credentials missing")

symbol = "SPY"

url = (
    "https://data.alpaca.markets/"
    f"v1beta1/options/snapshots/{symbol}"
)

params = {
    "feed": "indicative",
    "limit": 10
}

try:
    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=30
    )

    print("HTTP Status:", response.status_code)

    if response.status_code == 200:
        data = response.json()
        snapshots = data.get("snapshots") or {}

        print("Contracts received:", len(snapshots))
        print("Feed: INDICATIVE")
        print("More pages:", bool(data.get("next_page_token")))

        for contract, details in snapshots.items():
            quote = details.get("latestQuote") or {}
            trade = details.get("latestTrade") or {}
            greeks = details.get("greeks") or {}

            print("\nContract:", contract)
            print("Bid:", quote.get("bp"))
            print("Ask:", quote.get("ap"))
            print("Quote timestamp:", quote.get("t"))
            print("Last price:", trade.get("p"))
            print("Trade timestamp:", trade.get("t"))
            print("IV:", details.get("impliedVolatility"))
            print("Delta:", greeks.get("delta"))
            print("Gamma:", greeks.get("gamma"))
            print("Theta:", greeks.get("theta"))
            print("Vega:", greeks.get("vega"))

    else:
        print("Error:", response.text)

except requests.RequestException as error:
    print("Request failed:", error)
