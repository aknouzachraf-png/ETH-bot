import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
import time

# Page config
st.set_page_config(
    page_title="ETH/USDT Trading Bot",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Auto-refresh every 30 seconds
try:
    from streamlit_autorefresh import st_autorefresh
    st_autorefresh(interval=30000, key="dashboard_refresh")
except ImportError:
    pass

# --- Database helpers ---
DB_PATH = Path(__file__).parent / "data" / "trading_bot.db"


def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def load_trades():
    try:
        conn = get_connection()
        df = pd.read_sql_query(
            "SELECT * FROM trades ORDER BY timestamp DESC", conn
        )
        conn.close()
        return df
    except Exception:
        return pd.DataFrame()


def load_bot_status():
    try:
        conn = get_connection()
        df = pd.read_sql_query(
            "SELECT * FROM bot_status ORDER BY timestamp DESC LIMIT 100", conn
        )
        conn.close()
        return df
    except Exception:
        return pd.DataFrame()


def load_latest_status():
    try:
        conn = get_connection()
        row = conn.execute(
            "SELECT * FROM bot_status ORDER BY id DESC LIMIT 1"
        ).fetchone()
        conn.close()
        if row:
            return dict(row)
        return None
    except Exception:
        return None


# --- Fetch live price via CCXT ---
@st.cache_data(ttl=30)
def fetch_live_price():
    try:
        import ccxt
        exchange = ccxt.binance({"enableRateLimit": True})
        exchange.enable_demo_trading(True)
        ticker = exchange.fetch_ticker("ETH/USDT")
        return ticker.get("last"), ticker.get("percentage"), ticker.get("quoteVolume")
    except Exception:
        return None, None, None


@st.cache_data(ttl=60)
def fetch_ohlcv():
    try:
        import ccxt
        exchange = ccxt.binance({"enableRateLimit": True})
        exchange.enable_demo_trading(True)
        ohlcv = exchange.fetch_ohlcv("ETH/USDT", "1h", limit=100)
        df = pd.DataFrame(ohlcv, columns=["time", "open", "high", "low", "close", "volume"])
        df["time"] = pd.to_datetime(df["time"], unit="ms")
        df["MA20"] = df["close"].rolling(20).mean()
        df["MA50"] = df["close"].rolling(50).mean()
        return df
    except Exception:
        return pd.DataFrame()


# --- UI ---
st.title("📊 ETH/USDT Trading Bot Dashboard")

# Sidebar
st.sidebar.header("Bot Info")
st.sidebar.markdown("**Symbol:** ETH/USDT")
st.sidebar.markdown("**Timeframe:** 1H")
st.sidebar.markdown("**Strategy:** MA20/MA50 + BTC Score")

latest = load_latest_status()
if latest:
    last_ts = latest.get("timestamp", "")
    try:
        dt = datetime.fromisoformat(last_ts)
        age = (datetime.now() - dt).total_seconds()
        if age < 120:
            st.sidebar.success("🟢 Bot Online")
        elif age < 600:
            st.sidebar.warning("🟡 Bot Idle")
        else:
            st.sidebar.error("🔴 Bot Offline")
    except Exception:
        st.sidebar.info("⚪ Unknown")
    st.sidebar.markdown(f"**Last update:** {last_ts[:19]}")
else:
    st.sidebar.info("⚪ No status data yet")

# Top metric row
price, change_pct, volume = fetch_live_price()
col1, col2, col3, col4 = st.columns(4)

with col1:
    if price:
        st.metric("ETH/USDT Price", f"${price:,.2f}", f"{change_pct:+.2f}%" if change_pct else None)
    else:
        st.metric("ETH/USDT Price", "N/A")

with col2:
    if latest:
        st.metric("Balance", f"${latest.get('balance', 0):,.2f}")
    else:
        st.metric("Balance", "N/A")

with col3:
    if latest:
        pos = "Open" if latest.get("position_open") else "None"
        st.metric("Position", pos)
    else:
        st.metric("Position", "N/A")

with col4:
    if latest:
        dl = latest.get("daily_loss", 0)
        st.metric("Daily P&L", f"${-dl:,.2f}" if dl else "$0.00")
    else:
        st.metric("Daily P&L", "N/A")

# Price chart
st.subheader("Price Chart with Moving Averages")
ohlcv_df = fetch_ohlcv()

if not ohlcv_df.empty:
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        vertical_spacing=0.03, row_heights=[0.7, 0.3],
        subplot_titles=("ETH/USDT", "Volume")
    )

    fig.add_trace(go.Candlestick(
        x=ohlcv_df["time"], open=ohlcv_df["open"],
        high=ohlcv_df["high"], low=ohlcv_df["low"],
        close=ohlcv_df["close"], name="ETH/USDT"
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=ohlcv_df["time"], y=ohlcv_df["MA20"],
        line=dict(color="orange", width=1), name="MA20"
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=ohlcv_df["time"], y=ohlcv_df["MA50"],
        line=dict(color="blue", width=1), name="MA50"
    ), row=1, col=1)

    # Mark trades on chart
    trades_df = load_trades()
    if not trades_df.empty:
        buys = trades_df[trades_df["trade_type"] == "BUY"]
        sells = trades_df[trades_df["trade_type"] == "BUY"][trades_df["status"] == "closed"]

        if not buys.empty:
            fig.add_trace(go.Scatter(
                x=pd.to_datetime(buys["timestamp"]),
                y=buys["entry_price"],
                mode="markers", marker=dict(symbol="triangle-up", size=12, color="lime"),
                name="Buy"
            ), row=1, col=1)

        if not sells.empty and "exit_price" in sells.columns:
            valid_sells = sells.dropna(subset=["exit_price"])
            if not valid_sells.empty:
                fig.add_trace(go.Scatter(
                    x=pd.to_datetime(valid_sells["timestamp"]),
                    y=valid_sells["exit_price"],
                    mode="markers", marker=dict(symbol="triangle-down", size=12, color="red"),
                    name="Sell"
                ), row=1, col=1)

    fig.add_trace(go.Bar(
        x=ohlcv_df["time"], y=ohlcv_df["volume"],
        marker_color="rgba(100,100,200,0.4)", name="Volume"
    ), row=2, col=1)

    fig.update_layout(
        height=600, xaxis_rangeslider_visible=False,
        template="plotly_dark", showlegend=True,
        margin=dict(l=0, r=0, t=30, b=0)
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Unable to fetch price data")

# Trade history and performance
col_left, col_right = st.columns([3, 2])

with col_left:
    st.subheader("Trade History")
    trades_df = load_trades()
    if not trades_df.empty:
        display_cols = ["timestamp", "trade_type", "entry_price", "exit_price",
                        "size", "pnl", "pnl_percent", "status"]
        available_cols = [c for c in display_cols if c in trades_df.columns]
        display_df = trades_df[available_cols].copy()

        if "pnl" in display_df.columns:
            display_df["pnl"] = display_df["pnl"].apply(
                lambda x: f"${x:,.2f}" if pd.notna(x) else "-"
            )
        if "pnl_percent" in display_df.columns:
            display_df["pnl_percent"] = display_df["pnl_percent"].apply(
                lambda x: f"{x:.2f}%" if pd.notna(x) else "-"
            )
        if "entry_price" in display_df.columns:
            display_df["entry_price"] = display_df["entry_price"].apply(lambda x: f"${x:,.2f}")
        if "exit_price" in display_df.columns:
            display_df["exit_price"] = display_df["exit_price"].apply(
                lambda x: f"${x:,.2f}" if pd.notna(x) else "-"
            )

        st.dataframe(display_df, use_container_width=True, hide_index=True)
    else:
        st.info("No trades recorded yet")

with col_right:
    st.subheader("Performance Metrics")
    if not trades_df.empty:
        closed = trades_df[trades_df["status"] == "closed"]
        if not closed.empty and "pnl" in closed.columns:
            total_pnl = closed["pnl"].sum()
            wins = closed[closed["pnl"] > 0]
            losses = closed[closed["pnl"] < 0]
            win_rate = len(wins) / len(closed) * 100 if len(closed) > 0 else 0

            m1, m2 = st.columns(2)
            m1.metric("Total Trades", len(closed))
            m2.metric("Win Rate", f"{win_rate:.1f}%")

            m3, m4 = st.columns(2)
            m3.metric("Total P&L", f"${total_pnl:,.2f}")
            avg_win = wins["pnl"].mean() if len(wins) > 0 else 0
            m4.metric("Avg Win", f"${avg_win:,.2f}")

            m5, m6 = st.columns(2)
            avg_loss = losses["pnl"].mean() if len(losses) > 0 else 0
            m5.metric("Avg Loss", f"${avg_loss:,.2f}")
            pf = abs(wins["pnl"].sum() / losses["pnl"].sum()) if len(losses) > 0 and losses["pnl"].sum() != 0 else 0
            m6.metric("Profit Factor", f"{pf:.2f}")
        else:
            st.info("No closed trades yet")
    else:
        st.info("No data available")

# Equity curve
st.subheader("Equity Curve")
status_df = load_bot_status()
if not status_df.empty and "balance" in status_df.columns:
    status_df["timestamp"] = pd.to_datetime(status_df["timestamp"])
    status_df = status_df.sort_values("timestamp")

    fig_eq = go.Figure()
    fig_eq.add_trace(go.Scatter(
        x=status_df["timestamp"], y=status_df["balance"],
        mode="lines", fill="tozeroy",
        line=dict(color="cyan", width=2),
        fillcolor="rgba(0,255,255,0.1)",
        name="Balance"
    ))
    fig_eq.update_layout(
        height=300, template="plotly_dark",
        yaxis_title="USDT", xaxis_title="Time",
        margin=dict(l=0, r=0, t=10, b=0)
    )
    st.plotly_chart(fig_eq, use_container_width=True)
else:
    st.info("No balance history yet")

# Risk panel
st.subheader("Risk Management")
if latest:
    r1, r2, r3 = st.columns(3)
    balance = latest.get("balance", 0)
    daily_loss = latest.get("daily_loss", 0)
    daily_limit = balance * 0.06 if balance else 0

    r1.metric("Current Balance", f"${balance:,.2f}")
    r2.metric("Daily Loss", f"${daily_loss:,.2f}")
    r3.metric("Daily Limit (6%)", f"${daily_limit:,.2f}")

    if daily_limit > 0:
        usage = min(abs(daily_loss) / daily_limit, 1.0)
        st.progress(usage, text=f"Risk usage: {usage*100:.1f}%")
else:
    st.info("No risk data available")

# Footer
st.markdown("---")
st.caption(f"Last refreshed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Auto-refresh: 30s")
