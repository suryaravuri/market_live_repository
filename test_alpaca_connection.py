
import os
import requests
from dotenv import load_dotenv

load_dotenv(".env", override=True)

API_KEY = os.getenv("ALPACA_API_KEY")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")
FEED = os.getenv("ALPACA_FEED", "iex")

url = "https://data.alpaca.markets/v2/stocks/AAPL/quotes/latest"

headers = {
    "APCA-API-KEY-ID": API_KEY,
    "APCA-API-SECRET-KEY": SECRET_KEY
}

params = {"feed": FEED}

try:
    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=15
    )

    print("HTTP Status:", response.status_code)

    if response.status_code == 200:
        data = response.json()
        quote = data.get("quote", {})
        print("Alpaca connection successful!")
        print("Symbol:", data.get("symbol"))
        print("Bid:", quote.get("bp"))
        print("Ask:", quote.get("ap"))
    else:
        print("Alpaca API response:", response.text[:500])

except requests.RequestException as exc:
    print("Connection error:", str(exc))
