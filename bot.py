import os
import ccxt
import time
import requests
import pandas as pd
from datetime import datetime

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

TIMEFRAME = "15m"
VOLUME_MULTIPLIER = 2.5
LOOKBACK_BREAK = 16
EMA_PERIOD = 50
CHECK_INTERVAL = 90

exchange = ccxt.gate({
    "apiKey": os.environ.get("GATE_API_KEY"),
    "secret": os.environ.get("GATE_SECRET"),
    "enableRateLimit": True,
    "options": {"defaultType": "swap"}
})

last_signals = {}

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML"}
    try:
        response = requests.post(url, json=payload, timeout=10)
        if not response.ok:
            print("Telegram error:", response.status_code, response.text)
    except Exception as e:
        print("Telegram error:", e)

def get_symbols():
    markets = exchange.load_markets()
    symbols = []
    for symbol, market in markets.items():
        if (market.get("swap") and market.get("quote") == "USDT" and market.get("active")
            and "BTC/USDT" not in symbol and "ETH/USDT" not in symbol):
            symbols.append(symbol)
    return symbols

def check_symbol(symbol):
    try:
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=60)
        if len(ohlcv) < 55:
            return None
        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["ema"] = df["close"].ewm(span=EMA_PERIOD, adjust=False).mean()
        df["vol_sma"] = df["volume"].rolling(20).mean()
        last = df.iloc[-1]
        vol_condition = last["volume"] >= last["vol_sma"] * VOLUME_MULTIPLIER
        high_break = last["close"] > df["high"].iloc[-LOOKBACK_BREAK-1:-1].max()
        low_break = last["close"] < df["low"].iloc[-LOOKBACK_BREAK-1:-1].min()
        if vol_condition and high_break and last["close"] > last["ema"]:
            return "LONG"
        if vol_condition and low_break and last["close"] < last["ema"]:
            return "SHORT"
        return None
    except Exception as e:
        print(f"Error {symbol}: {e}")
        return None

def main():
    missing = [name for name in ("TELEGRAM_TOKEN", "CHAT_ID", "GATE_API_KEY", "GATE_SECRET") if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"Missing environment variables: {', '.join(missing)}")
    send_telegram("✅ Бот запущений\nСтратегія: Volume Breakout + EMA50\nБіржа: Gate.io Futures\nБез BTC і ETH")
    symbols = get_symbols()
    print(f"Знайдено {len(symbols)} пар")
    while True:
        try:
            for symbol in symbols:
                signal = check_symbol(symbol)
                if signal:
                    key = f"{symbol}_{signal}"
                    now = time.time()
                    if key not in last_signals or now - last_signals[key] > 3600:
                        last_signals[key] = now
                        emoji = "🟢" if signal == "LONG" else "🔴"
                        msg = f"{emoji} <b>{signal}</b>\n{symbol}\nТаймфрейм: {TIMEFRAME}"
                        send_telegram(msg)
                        print(msg)
                time.sleep(0.3)
            print(f"Цикл завершено. Чекаю {CHECK_INTERVAL} сек...")
            time.sleep(CHECK_INTERVAL)
        except Exception as e:
            print("Main error:", e)
            time.sleep(30)

if __name__ == "__main__":
    main()
