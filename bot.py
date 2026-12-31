import ccxt
import time
import requests
import pandas as pd
import math

TELEGRAM_TOKEN = "9213229608:AAGJ45vG6Leqp581qoSUFBRvWTSb3AGbqOo"
CHAT_ID = "6692671628"
GATE_API_KEY = "eb50df6852a872772e23323368ad674f"
GATE_SECRET = "2f57f357a2e257d74a0fa4ddcda1658fc294cabe2d8a9b626235d68ea7e84f44"

TIMEFRAME = "15m"
VOLUME_MULTIPLIER = 2.5
LOOKBACK_BREAK = 16
EMA_PERIOD = 50
CHECK_INTERVAL = 90
LEVERAGE = 15

exchange = ccxt.gate({
    "apiKey": GATE_API_KEY,
    "secret": GATE_SECRET,
    "enableRateLimit": True,
    "options": {"defaultType": "swap"}
})

open_positions = {}

def send_telegram(text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=10
        )
    except Exception as e:
        print("TG error:", e)

def set_leverage(symbol):
    try:
        exchange.set_leverage(LEVERAGE, symbol)
    except:
        pass

def get_balance():
    try:
        bal = exchange.fetch_balance()
        return float(bal["USDT"]["free"])
    except:
        return 100

def get_min_amount(symbol):
    try:
        market = exchange.market(symbol)
        min_amount = market.get("limits", {}).get("amount", {}).get("min", 1)
        precision = market.get("precision", {}).get("amount", 1)
        return max(min_amount or 1, 10 ** -precision if precision else 1)
    except:
        return 1

def calc_size(symbol, price):
    balance = get_balance()
    notional = min(balance * 0.3 * LEVERAGE, 600)
    raw_size = notional / price
    min_size = get_min_amount(symbol)
    size = max(raw_size, min_size)
    # Округлення вгору до мінімальної точності
    precision = exchange.market(symbol).get("precision", {}).get("amount", 0)
    if precision:
        factor = 10 ** precision
        size = math.ceil(size * factor) / factor
    return round(size, 6)

def open_position(symbol, side, price):
    try:
        set_leverage(symbol)
        size = calc_size(symbol, price)
        order_side = "buy" if side == "LONG" else "sell"
        exchange.create_market_order(symbol, order_side, size)
        open_positions[symbol] = {"side": side, "entry": price, "size": size}
        emoji = "🟢" if side == "LONG" else "🔴"
        send_telegram(f"{emoji} <b>ВХІД {side}</b>\n{symbol}\nЦіна: {price}\nРозмір: {size}")
    except Exception as e:
        send_telegram(f"❌ Помилка входу {symbol}: {str(e)[:120]}")

def close_position(symbol, reason=""):
    if symbol not in open_positions:
        return
    pos = open_positions[symbol]
    try:
        close_side = "sell" if pos["side"] == "LONG" else "buy"
        exchange.create_market_order(symbol, close_side, pos["size"])
        send_telegram(f"⚪ <b>ВИХІД</b>\n{symbol}\nПричина: {reason}")
        del open_positions[symbol]
    except Exception as e:
        send_telegram(f"❌ Помилка виходу {symbol}: {str(e)[:120]}")

def get_symbols():
    markets = exchange.load_markets()
    symbols = []
    for s, m in markets.items():
        if m.get("swap") and m.get("quote") == "USDT" and m.get("active") and "BTC" not in s and "ETH" not in s:
            symbols.append(s)
    return symbols

def check_and_trade(symbol):
    try:
        ohlcv = exchange.fetch_ohlcv(symbol, TIMEFRAME, limit=60)
        if len(ohlcv) < 55:
            return
        df = pd.DataFrame(ohlcv, columns=["t","o","h","l","c","v"])
        df["ema"] = df["c"].ewm(span=EMA_PERIOD, adjust=False).mean()
        df["vol_sma"] = df["v"].rolling(20).mean()
        last = df.iloc[-1]
        price = last["c"]

        vol_ok = last["v"] >= last["vol_sma"] * VOLUME_MULTIPLIER
        high_break = price > df["h"].iloc[-LOOKBACK_BREAK-1:-1].max()
        low_break = price < df["l"].iloc[-LOOKBACK_BREAK-1:-1].min()

        signal = None
        if vol_ok and high_break and price > last["ema"]:
            signal = "LONG"
        elif vol_ok and low_break and price < last["ema"]:
            signal = "SHORT"

        if symbol in open_positions:
            pos = open_positions[symbol]
            if (pos["side"] == "LONG" and price < last["ema"]) or (pos["side"] == "SHORT" and price > last["ema"]):
                close_position(symbol, "Повернення до EMA")
            elif signal and signal != pos["side"]:
                close_position(symbol, "Зворотний сигнал")

        if signal and symbol not in open_positions:
            open_position(symbol, signal, price)

    except Exception as e:
        print(f"Error {symbol}: {e}")

def main():
    send_telegram("✅ Бот запущений (реальні угоди)\nПлече: 15x")
    symbols = get_symbols()
    print(f"Пар: {len(symbols)}")
    while True:
        try:
            for s in symbols:
                check_and_trade(s)
                time.sleep(0.5)
            time.sleep(CHECK_INTERVAL)
        except Exception as e:
            print("Main error:", e)
            time.sleep(30)

if __name__ == "__main__":
    main()
