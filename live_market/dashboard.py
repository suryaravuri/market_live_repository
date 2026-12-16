
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from streamlit_autorefresh import st_autorefresh

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_DIR = ROOT / "data" / "live" / "analysis"

SYMBOLS = ["SPY", "QQQ", "DIA", "NVDA", "AAPL", "TSLA"]

NAMES = {
    "SPY": "S&P 500 ETF",
    "QQQ": "Nasdaq-100 ETF",
    "DIA": "Dow Jones ETF",
    "NVDA": "NVIDIA",
    "AAPL": "Apple",
    "TSLA": "Tesla"
}

st.set_page_config(
    page_title="Trading Edge Live",
    page_icon="📈",
    layout="wide"
)

st.markdown("""
<style>

.stApp {
    background-color: #080f1c;
    color: #f1f5f9;
}

[data-testid="stMetric"] {
    background-color: #111c2e;
    border: 1px solid #263449;
    border-radius: 12px;
    padding: 16px;
}

[data-testid="stMetricValue"] {
    color: #FFFFFF !important;
    font-weight: 700;
    font-size: 32px;
}

[data-testid="stMetricLabel"] {
    color: #94A3B8 !important;
}

[data-testid="stMetricLabel"] p {
    color: #94A3B8 !important;
}

[data-testid="stSidebar"] {
    background-color: #111c2e;
}

[data-testid="stHeader"] {
    background-color: #080f1c;
}

</style>
""", unsafe_allow_html=True)

st_autorefresh(interval=5000, key="market_refresh")

st.title("📈 TRADING EDGE")
st.caption("LIVE MARKET INTELLIGENCE | US & INDIA")

market = st.sidebar.radio(
    "Select market",
    ["US Market", "Indian Market"]
)

st.sidebar.info(
    "Data provider: Alpaca IEX\n\n"
    "Analysis timeframe: 1 minute\n\n"
    "Dashboard refresh: 5 seconds"
)

if market == "Indian Market":
    st.warning("Zerodha integration is pending.")
    st.stop()


def load_analysis():
    records = []

    for symbol in SYMBOLS:
        path = ANALYSIS_DIR / f"{symbol}_latest.json"

        if not path.exists():
            continue

        try:
            record = json.loads(
                path.read_text(encoding="utf-8")
            )

            records.append(record)

        except (OSError, ValueError):
            continue

    return pd.DataFrame(records)


def format_value(value, decimals=2):
    if value is None or pd.isna(value):
        return "N/A"

    return f"{float(value):,.{decimals}f}"


df = load_analysis()

if df.empty:
    st.warning("Waiting for market analysis data...")
    st.stop()

df["timestamp"] = pd.to_datetime(
    df["timestamp"], utc=True, errors="coerce"
)

now = pd.Timestamp.now(tz="UTC")

df["candle_end"] = (
    df["timestamp"] + pd.Timedelta(minutes=1)
)

df["age_seconds"] = (
    now - df["candle_end"]
).dt.total_seconds()

df["data_status"] = df["age_seconds"].apply(
    lambda age: (
        "CURRENT"
        if pd.notna(age) and 0 <= age <= 180
        else "STALE"
    )
)

fresh = df[df["data_status"] == "CURRENT"]

if len(fresh) != len(SYMBOLS):
    st.warning(
        "Some symbols have missing or stale data. "
        "Check market hours and collector status."
    )
else:
    st.success("All six symbols have recent candle data.")

st.subheader("US Market Overview")

cols = st.columns(3)

for col, symbol in zip(cols, ["SPY", "QQQ", "DIA"]):
    row = df[df["symbol"] == symbol]

    with col:
        if row.empty:
            st.metric(symbol, "N/A")
            continue

        item = row.iloc[0]

        st.metric(
            f"{symbol} | {NAMES[symbol]}",
            f"${format_value(item['price'], 3)}"
        )

        status_color = (
            "green"
            if item["data_status"] == "CURRENT"
            else "orange"
        )

        trend_color = {
            "BULLISH": "green",
            "BEARISH": "red",
            "SIDEWAYS": "gray"
        }.get(item["trend"], "gray")

        st.markdown(
            f":{trend_color}[{item['trend']}] | "
            f":{status_color}[{item['data_status']}]"
        )

        st.caption(
            f"Candle age: {item['age_seconds']:.0f} seconds"
        )

st.subheader("Stock Watchlist")

cols = st.columns(3)

for col, symbol in zip(cols, ["NVDA", "AAPL", "TSLA"]):
    row = df[df["symbol"] == symbol]

    with col:
        if row.empty:
            st.metric(symbol, "N/A")
            continue

        item = row.iloc[0]

        st.metric(
            f"{symbol} | {NAMES[symbol]}",
            f"${format_value(item['price'], 3)}"
        )

        st.caption(
            f"{item['trend']} | {item['data_status']}"
        )

st.divider()

bullish = int((fresh["trend"] == "BULLISH").sum())
bearish = int((fresh["trend"] == "BEARISH").sum())
sideways = int((fresh["trend"] == "SIDEWAYS").sum())

st.subheader("Watchlist Trend Distribution")

c1, c2, c3 = st.columns(3)

c1.metric("Bullish", bullish)
c2.metric("Bearish", bearish)
c3.metric("Sideways", sideways)

fig = go.Figure(data=[go.Pie(
    labels=["Bullish", "Bearish", "Sideways"],
    values=[bullish, bearish, sideways],
    hole=0.65,
    marker=dict(
        colors=["#22c55e", "#ef4444", "#94a3b8"]
    )
)])

fig.update_layout(
    template="plotly_dark",
    height=300,
    paper_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=10, r=10, t=10, b=10)
)

if bullish + bearish + sideways:
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("No recent classified candles available.")

st.subheader("Live Technical Scanner")

columns = [
    "symbol", "price", "trend", "rsi",
    "ema_9", "ema_20", "ema_50", "ema_200",
    "session_vwap", "support", "resistance",
    "relative_volume", "data_status"
]

st.dataframe(
    df.reindex(columns=columns),
    use_container_width=True,
    hide_index=True
)

st.divider()

st.subheader("Detailed Symbol Analysis")

selected = st.selectbox(
    "Select symbol",
    df["symbol"].tolist()
)

row = df[df["symbol"] == selected].iloc[0]

c1, c2, c3, c4 = st.columns(4)

c1.metric("Price", format_value(row["price"], 3))
c2.metric("RSI", format_value(row["rsi"]))
c3.metric("VWAP", format_value(row["session_vwap"]))
c4.metric("ATR", format_value(row["atr"], 4))

levels = {
    "Support": row.get("support"),
    "Resistance": row.get("resistance"),
    "EMA 9": row.get("ema_9"),
    "EMA 20": row.get("ema_20"),
    "EMA 50": row.get("ema_50"),
    "EMA 200": row.get("ema_200"),
    "VWAP": row.get("session_vwap"),
    "Current Price": row.get("price")
}

level_fig = go.Figure()

for label, value in levels.items():
    if value is not None and pd.notna(value):
        level_fig.add_trace(go.Scatter(
            x=[0, 1],
            y=[value, value],
            mode="lines",
            name=label,
            hovertemplate=f"{label}: %{{y:.3f}}"
        ))

level_fig.update_layout(
    title=f"{selected} Technical Price Levels",
    template="plotly_dark",
    height=400,
    xaxis=dict(visible=False),
    yaxis_title="Price (USD)",
    paper_bgcolor="rgba(0,0,0,0)"
)

st.plotly_chart(
    level_fig,
    use_container_width=True
)

st.subheader("Automated Market Commentary")

if row["data_status"] != "CURRENT":
    st.warning(
        f"{selected}: Data is stale. "
        "Current market commentary is unavailable."
    )

else:
    price = row.get("price")
    vwap = row.get("session_vwap")

    if pd.notna(price) and pd.notna(vwap):
        position = (
            "above" if price > vwap
            else "below" if price < vwap
            else "at"
        )

        vwap_text = (
            f"The price is {position} "
            "the calculated session VWAP."
        )
    else:
        vwap_text = "Session VWAP is unavailable."

    commentary = (
        f"{NAMES.get(selected, selected)} "
        f"has a latest candle close of "
        f"${format_value(price, 3)}. "
        f"The short-term trend classification is "
        f"{str(row['trend']).lower()}. "
        f"RSI is {format_value(row.get('rsi'))}. "
        f"{vwap_text} "
        f"Preliminary support is "
        f"{format_value(row.get('support'), 3)}, "
        f"with resistance at "
        f"{format_value(row.get('resistance'), 3)}."
    )

    st.info(commentary)

st.caption(
    "Candle timestamp: "
    f"{row['timestamp']} | Feed: IEX"
)

st.divider()

st.caption(
    "Trading Edge | Educational market analysis | "
    "ETF proxies are not official index values | "
    "No automated order execution"
)
