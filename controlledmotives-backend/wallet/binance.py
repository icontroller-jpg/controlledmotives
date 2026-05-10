# wallet/binance.py

import requests


BINANCE_BASE_URL = "https://api.binance.com"


def get_market_price(symbol="ETHUSDT"):
    """
    Fetch live market price from Binance.

    Example:
        ETHUSDT
        BTCUSDT
    """

    url = f"{BINANCE_BASE_URL}/api/v3/ticker/price"

    response = requests.get(
        url,
        params={"symbol": symbol},
        timeout=10,
    )

    response.raise_for_status()

    data = response.json()

    return float(data["price"])