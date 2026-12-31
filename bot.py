import ccxt
import time
import requests
import pandas as pd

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
VIRTUAL_DEPOSIT = 100

exchange = ccxt.gate({
    "apiKey": GATE_API_KEY,
    "secret": GATE_SECRET,
    "enableRateLimit": True,
    "options": {"defaultType": "swap"}
})

open_positions = {}  # тільки віртуальні

def send_telegram(text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=10
        )
    except Exception as e:
        print("TG error:", e)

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

        # Вихід (віртуальний)
        if symbol in open_positions:
            pos = open_positions[symbol]
            if (pos["side"] == "LONG" and price < last["ema"]) or (pos["side"] == "SHORT" and price > last["ema"]):
                pnl = (price - pos["entry"]) / pos["entry"] * 100 * LEVERAGE
                if pos["side"] == "SHORT":
                    pnl = -pnl
                send_telegram(f"⚪ <b>ВИХІД</b>\n{symbol}\nПричина: EMA\nPnL: {pnl:.1f}%")
                del open_positions[symbol]
            elif signal and signal != pos["side"]:
                send_telegram(f"⚪ <b>ВИХІД</b>\n{symbol}\nПричина: зворотний сигнал")
                del open_positions[symbol]

        # Вхід (віртуальний)
        if signal and symbol not in open_positions:
            open_positions[symbol] = {"side": signal, "entry": price}
            emoji = "🟢" if signal == "LONG" else "🔴"
            send_telegram(f"{emoji} <b>ВХІД {signal}</b>\n{symbol}\nЦіна: {price}\n(умовна торгівля)")

    except Exception as e:
        print(f"Error {symbol}: {e}")

def main():
    send_telegram("✅ Бот запущений (умовна торгівля)\nПлече: 15x\nДепозит: $100")
    symbols = get_symbols()
    print(f"Пар: {len(symbols)}")
    while True:
        try:
            for s in symbols:
                check_and_trade(s)
                time.sleep(0.4)
            time.sleep(CHECK_INTERVAL)
        except Exception as e:
            print("Main error:", e)
            time.sleep(30)

if __name__ == "__main__":
    main()
