import streamlit as st
import yfinance as yf
import plotly.graph_objects as go
import plotly.subplots as sp
import pandas as pd
from datetime import datetime

st.set_page_config(
    page_title="Energy Dashboard",
    page_icon="⚡",
    layout="wide",
)

st.title("Energy Dashboard")
st.caption(f"Data via Yahoo Finance · Refreshed {datetime.now().strftime('%Y-%m-%d %H:%M')}")

# ── Sidebar controls ──────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Settings")
    period = st.selectbox(
        "Time period",
        options=["1mo", "3mo", "6mo", "1y", "2y", "5y"],
        index=2,
    )
    interval = st.selectbox(
        "Interval",
        options=["1d", "1wk", "1mo"],
        index=0,
    )
    st.divider()
    st.subheader("Energy stocks")
    show_xom  = st.checkbox("ExxonMobil (XOM)",  value=True)
    show_cvx  = st.checkbox("Chevron (CVX)",      value=True)
    show_bp   = st.checkbox("BP (BP)",            value=False)
    show_shel = st.checkbox("Shell (SHEL)",       value=False)
    show_xle  = st.checkbox("Energy ETF (XLE)",   value=True)

# ── Data loading ──────────────────────────────────────────────────────────────
COMMODITIES = {
    "Brent Crude ($/bbl)": "BZ=F",
    "WTI Crude ($/bbl)":   "CL=F",
    "Natural Gas ($/MMBtu)": "NG=F",
    "Gasoline ($/gal)":    "RB=F",
}

STOCK_MAP = {
    "XOM":  show_xom,
    "CVX":  show_cvx,
    "BP":   show_bp,
    "SHEL": show_shel,
    "XLE":  show_xle,
}
selected_stocks = [t for t, on in STOCK_MAP.items() if on]

@st.cache_data(ttl=900)  # 15-minute cache
def fetch(tickers: list[str], period: str, interval: str) -> dict[str, pd.DataFrame]:
    data = {}
    for t in tickers:
        df = yf.Ticker(t).history(period=period, interval=interval)
        if not df.empty:
            data[t] = df
    return data

all_tickers = list(COMMODITIES.values()) + selected_stocks
with st.spinner("Fetching market data…"):
    raw = fetch(all_tickers, period, interval)

# ── Helper ────────────────────────────────────────────────────────────────────
def latest(ticker: str) -> float | None:
    df = raw.get(ticker)
    return float(df["Close"].iloc[-1]) if df is not None and not df.empty else None

def change_pct(ticker: str) -> float | None:
    df = raw.get(ticker)
    if df is None or len(df) < 2:
        return None
    return (df["Close"].iloc[-1] - df["Close"].iloc[-2]) / df["Close"].iloc[-2] * 100

def delta_str(ticker: str) -> str:
    pct = change_pct(ticker)
    return f"{pct:+.2f}%" if pct is not None else "n/a"

# ── Section 1: commodity spot prices ─────────────────────────────────────────
st.subheader("Commodity Prices")
cols = st.columns(len(COMMODITIES))
for col, (label, ticker) in zip(cols, COMMODITIES.items()):
    price = latest(ticker)
    with col:
        st.metric(
            label=label,
            value=f"${price:.2f}" if price else "—",
            delta=delta_str(ticker),
        )

# ── Section 2: commodity price history ───────────────────────────────────────
st.subheader("Commodity Price History")
tab_brent, tab_wti, tab_ng, tab_gasoline = st.tabs(list(COMMODITIES.keys()))

def price_chart(ticker: str, name: str, color: str) -> go.Figure:
    df = raw.get(ticker)
    fig = go.Figure()
    if df is not None and not df.empty:
        fig.add_trace(go.Scatter(
            x=df.index, y=df["Close"],
            name=name, line=dict(color=color, width=2),
            fill="tozeroy", fillcolor=color.replace(")", ",0.08)").replace("rgb", "rgba"),
        ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=24, b=0),
        height=300,
        yaxis_title="Price (USD)",
        hovermode="x unified",
        showlegend=False,
    )
    return fig

with tab_brent:
    st.plotly_chart(price_chart("BZ=F", "Brent Crude", "rgb(220,50,50)"),   use_container_width=True)
with tab_wti:
    st.plotly_chart(price_chart("CL=F", "WTI Crude",   "rgb(200,120,40)"),  use_container_width=True)
with tab_ng:
    st.plotly_chart(price_chart("NG=F", "Natural Gas",  "rgb(50,130,220)"),  use_container_width=True)
with tab_gasoline:
    st.plotly_chart(price_chart("RB=F", "Gasoline",     "rgb(80,180,80)"),   use_container_width=True)

# ── Section 3: energy stocks ──────────────────────────────────────────────────
if selected_stocks:
    st.subheader("Energy Stocks")

    metric_cols = st.columns(len(selected_stocks))
    for col, ticker in zip(metric_cols, selected_stocks):
        price = latest(ticker)
        with col:
            st.metric(
                label=ticker,
                value=f"${price:.2f}" if price else "—",
                delta=delta_str(ticker),
            )

    fig = go.Figure()
    for ticker in selected_stocks:
        df = raw.get(ticker)
        if df is None or df.empty:
            continue
        # Normalise to 100 so different-priced stocks are comparable
        base = df["Close"].iloc[0]
        fig.add_trace(go.Scatter(
            x=df.index,
            y=(df["Close"] / base) * 100,
            name=ticker,
            mode="lines",
            line=dict(width=2),
        ))
    fig.update_layout(
        height=360,
        yaxis_title="Indexed price (base = 100)",
        hovermode="x unified",
        margin=dict(l=0, r=0, t=8, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    st.plotly_chart(fig, use_container_width=True)

# ── Section 4: spread ─────────────────────────────────────────────────────────
brent = raw.get("BZ=F")
wti   = raw.get("CL=F")
if brent is not None and wti is not None:
    st.subheader("Brent–WTI Spread")
    spread = brent["Close"].reindex(wti.index, method="nearest") - wti["Close"]
    fig = go.Figure(go.Scatter(
        x=spread.index, y=spread,
        fill="tozeroy",
        line=dict(color="rgb(160,80,200)", width=2),
    ))
    fig.update_layout(
        height=260,
        yaxis_title="Spread ($/bbl)",
        hovermode="x unified",
        margin=dict(l=0, r=0, t=8, b=0),
    )
    st.plotly_chart(fig, use_container_width=True)
