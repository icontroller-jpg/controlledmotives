# wallet/binance.py

import requests


BINANCE_BASE_URL = "https://api.binance.com"


def get_market_price(symbol="ETHUSDT"):
    url = "https://api.binance.com/api/v3/ticker/price"
    response = requests.get(url, params={"symbol": symbol}, timeout=10)
    response.raise_for_status()
    return float(response.json()["price"])


# alias for backward compatibility
get_quote = get_market_price