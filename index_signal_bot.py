"""NIFTY / BANKNIFTY signal bot (EMA 9/21 + RSI 14, 15-minute candles).

Install : pip install yfinance pandas requests
Backtest: python index_signal_bot.py backtest
Live    : python index_signal_bot.py
"""
import csv
import os
import sys
import time

import pandas as pd
import requests

SYMBOLS = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK"}
TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
TZ = "Asia/Kolkata"
CANDLE = pd.Timedelta(minutes=15)
COST_PCT = 0.05  # andaazan kharcha + slippage, har trade par


def fetch(ticker, period):
    import yfinance as yf
    df = yf.Ticker(ticker).history(period=period, interval="15m")
    if df.empty:
        return df
    df.index = df.index.tz_convert(TZ)
    df = df.dropna(subset=["Open", "Close"])
    # sirf poori ban chuki candles
    return df[df.index + CANDLE <= pd.Timestamp.now(tz=TZ)]


def add_signals(df):
    df = df.copy()
    close = df["Close"]
    fast = close.ewm(span=9, adjust=False).mean()
    slow = close.ewm(span=21, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["rsi"] = 100 - 100 / (1 + gain / loss)
    up = (fast > slow) & (fast.shift() <= slow.shift())
    down = (fast < slow) & (fast.shift() >= slow.shift())
    df["signal"] = ""
    df.loc[up & (df["rsi"] > 50), "signal"] = "BUY"
    df.loc[down & (df["rsi"] < 50), "signal"] = "SELL"
    return df


def backtest_trades(df):
    """Entry agli candle ke open par. Exit ulte signal ya din ke end par."""
    trades = []
    for _, day in df.groupby(df.index.date):
        side, entry = None, 0.0
        rows = list(day.itertuples())
        for prev, row in zip(rows, rows[1:]):
            sig = prev.signal
            if sig and sig != side:
                if side:
                    trades.append(pnl(side, entry, row.Open))
                side, entry = sig, row.Open
        if side:
            trades.append(pnl(side, entry, rows[-1].Close))
    return trades


def pnl(side, entry, exit_price):
    move = (exit_price - entry) / entry * 100
    return (move if side == "BUY" else -move) - COST_PCT


def backtest():
    for name, ticker in SYMBOLS.items():
        df = fetch(ticker, "60d")
        if df.empty:
            print(name, "- data nahi mila")
            continue
        t = backtest_trades(add_signals(df))
        if not t:
            print(name, "- koi trade nahi")
            continue
        wins = sum(x > 0 for x in t)
        print(f"{name}: trades={len(t)} wins={wins} losses={len(t) - wins} "
              f"win%={wins / len(t) * 100:.1f} net={sum(t):.2f}%")


def send(text):
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      data={"chat_id": CHAT_ID, "text": text}, timeout=15)
    if not r.ok:
        raise RuntimeError(f"Telegram error {r.status_code}: {r.text}")


def log_signal(row):
    new = not os.path.exists("signals.csv")
    with open("signals.csv", "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["candle_time", "index", "signal", "price", "rsi"])
        w.writerow(row)


def live():
    if not TOKEN or not CHAT_ID:
        sys.exit("TELEGRAM_TOKEN aur TELEGRAM_CHAT_ID set karein")
    send("Signal bot chalu ho gaya")
    sent = set()
    while True:
        for name, ticker in SYMBOLS.items():
            try:
                df = fetch(ticker, "10d")
                if df.empty:
                    continue
                last = add_signals(df).iloc[-1]
                when = last.name
                age = pd.Timestamp.now(tz=TZ) - (when + CANDLE)
                if not last["signal"] or (name, when) in sent:
                    continue
                if age > pd.Timedelta(minutes=20):  # purana signal mat bhejo
                    continue
                send(f"{last['signal']} {name}\nPrice: {last['Close']:.2f}\n"
                     f"RSI: {last['rsi']:.1f}\nCandle: {when:%d-%m %H:%M}\n"
                     "Sirf paper trading ke liye")
                sent.add((name, when))
                log_signal([when, name, last["signal"],
                            round(last["Close"], 2), round(last["rsi"], 1)])
            except Exception as e:
                msg = str(e).replace(TOKEN, "***")
                print(name, "error:", msg)
        time.sleep(60)


if __name__ == "__main__":
    backtest() if sys.argv[1:] == ["backtest"] else live()
