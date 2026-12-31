import streamlit as st

import index_signal_bot as bot

st.set_page_config(page_title="Index Signal", page_icon="📈")
st.title("📈 Index Signal")
name = st.radio("Index", list(bot.SYMBOLS), horizontal=True)


@st.cache_data(ttl=60)
def load(ticker):
    df = bot.fetch(ticker, "60d")
    return df if df.empty else bot.add_signals(df)


@st.fragment(run_every=60)  # har minute apne aap refresh
def screen(name):
    try:
        df = load(bot.SYMBOLS[name])
    except Exception as e:
        st.error(f"Data nahi aaya: {e}")
        return
    if df.empty:
        st.warning("Data nahi mila")
        return

    last = df.iloc[-1]
    a, b = st.columns(2)
    a.metric("Price", f"{last['Close']:,.2f}")
    b.metric("RSI", f"{last['rsi']:.1f}")
    st.caption(f"Aakhri candle: {last.name:%d-%m %H:%M} IST")

    signals = df[df["signal"] != ""]
    if last["signal"]:
        st.subheader(f"Naya signal: {last['signal']}")
    else:
        st.subheader("Abhi koi naya signal nahi")

    st.line_chart(df["Close"].tail(100).reset_index(drop=True))

    st.write("**Pichhle signals**")
    table = signals[["signal", "Close", "rsi"]].tail(10).iloc[::-1].round(2)
    table.index = table.index.strftime("%d-%m %H:%M")
    st.dataframe(table, use_container_width=True)

    trades = bot.backtest_trades(df)
    if trades:
        wins = sum(t > 0 for t in trades)
        st.write("**Backtest (60 din)**")
        x, y, z = st.columns(3)
        x.metric("Trades", len(trades))
        y.metric("Win %", f"{wins / len(trades) * 100:.1f}")
        z.metric("Net %", f"{sum(trades):.2f}")


screen(name)
st.info("Sirf paper trading aur seekhne ke liye. Signals galat ho sakte hain.")
