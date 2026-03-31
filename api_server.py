"""FastAPI backend for the trading bot dashboard."""
import sys
import json
import asyncio
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Add project root to path
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from config.config import Config
from config.logger import trading_logger

# ---------- Database helpers ----------

DB_PATH = Config.DATABASE_PATH


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


# ---------- Bot process manager ----------

import subprocess
import signal

bot_process = None


def start_bot():
    global bot_process
    if bot_process and bot_process.poll() is None:
        return {"status": "already_running", "pid": bot_process.pid}
    bot_process = subprocess.Popen(
        [sys.executable, str(ROOT / "bot_service.py")],
        cwd=str(ROOT),
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    return {"status": "started", "pid": bot_process.pid}


def stop_bot():
    global bot_process
    if bot_process and bot_process.poll() is None:
        bot_process.terminate()
        try:
            bot_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            bot_process.kill()
        pid = bot_process.pid
        bot_process = None
        return {"status": "stopped", "pid": pid}
    bot_process = None
    return {"status": "not_running"}


# ---------- WebSocket manager ----------

class ConnectionManager:
    def __init__(self):
        self.connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.connections.append(ws)

    def disconnect(self, ws: WebSocket):
        self.connections.remove(ws)

    async def broadcast(self, data: dict):
        for ws in self.connections[:]:
            try:
                await ws.send_json(data)
            except Exception:
                self.connections.remove(ws)


manager = ConnectionManager()


# ---------- Background price feed ----------

async def binance_ws_feed():
    """Stream live ETH/USDT and BTC/USDT prices from Binance WebSocket."""
    import websockets as ws_lib

    url = "wss://stream.binance.com:9443/ws/ethusdt@ticker/btcusdt@ticker"
    while True:
        try:
            async with ws_lib.connect(url) as websocket:
                trading_logger.info("WebSocket connected to Binance price stream")
                async for message in websocket:
                    data = json.loads(message)
                    payload = {
                        "type": "ticker",
                        "symbol": data.get("s", ""),
                        "price": float(data.get("c", 0)),
                        "change": float(data.get("P", 0)),
                        "high": float(data.get("h", 0)),
                        "low": float(data.get("l", 0)),
                        "volume": float(data.get("q", 0)),
                        "time": datetime.now().isoformat(),
                    }
                    await manager.broadcast(payload)
        except Exception as e:
            trading_logger.warning(f"WebSocket reconnecting: {e}")
            await asyncio.sleep(3)


# ---------- App lifecycle ----------

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(binance_ws_feed())
    yield
    task.cancel()


# ---------- FastAPI app ----------

app = FastAPI(title="Trading Bot API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Pydantic models ----------

class SettingsUpdate(BaseModel):
    stop_loss_percent: float | None = None
    take_profit_percent: float | None = None
    position_size_percent: float | None = None
    daily_loss_limit_percent: float | None = None


class ManualOrder(BaseModel):
    side: str  # "buy" or "sell"
    symbol: str = "ETHUSDT"


# ---------- REST endpoints ----------

# --- Overview ---

@app.get("/api/overview")
def get_overview():
    conn = get_db()
    latest = conn.execute(
        "SELECT * FROM bot_status ORDER BY id DESC LIMIT 1"
    ).fetchone()

    today = datetime.now().strftime("%Y-%m-%d")
    today_trades = conn.execute(
        "SELECT * FROM trades WHERE timestamp LIKE ? AND status='closed'",
        (f"{today}%",),
    ).fetchall()

    total_closed = conn.execute(
        "SELECT * FROM trades WHERE status='closed'"
    ).fetchall()
    conn.close()

    today_pnl = sum(t["pnl"] or 0 for t in today_trades)
    total_pnl = sum(t["pnl"] or 0 for t in total_closed)
    wins = [t for t in total_closed if (t["pnl"] or 0) > 0]
    win_rate = (len(wins) / len(total_closed) * 100) if total_closed else 0

    bot_running = bot_process is not None and bot_process.poll() is None

    result = {
        "balance": dict(latest)["balance"] if latest else Config.INITIAL_BALANCE,
        "daily_pnl": today_pnl,
        "total_pnl": total_pnl,
        "total_trades": len(total_closed),
        "today_trades": len(today_trades),
        "win_rate": round(win_rate, 2),
        "position_open": bool(latest and dict(latest).get("position_open")),
        "bot_running": bot_running,
        "last_update": dict(latest)["timestamp"] if latest else None,
        "daily_loss": dict(latest).get("daily_loss", 0) if latest else 0,
    }
    return result


# --- Trades ---

@app.get("/api/trades")
def get_trades(limit: int = 100, status: str | None = None):
    conn = get_db()
    if status:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status=? ORDER BY timestamp DESC LIMIT ?",
            (status, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM trades ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    conn.close()
    return rows_to_dicts(rows)


# --- Performance ---

@app.get("/api/performance")
def get_performance():
    conn = get_db()
    closed = conn.execute(
        "SELECT * FROM trades WHERE status='closed' ORDER BY timestamp"
    ).fetchall()
    status_rows = conn.execute(
        "SELECT * FROM bot_status ORDER BY timestamp"
    ).fetchall()
    conn.close()

    closed = rows_to_dicts(closed)
    wins = [t for t in closed if (t["pnl"] or 0) > 0]
    losses = [t for t in closed if (t["pnl"] or 0) < 0]

    total_win_pnl = sum(t["pnl"] for t in wins) if wins else 0
    total_loss_pnl = abs(sum(t["pnl"] for t in losses)) if losses else 0

    return {
        "total_trades": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(closed) * 100, 2) if closed else 0,
        "profit_factor": round(total_win_pnl / total_loss_pnl, 2) if total_loss_pnl else 0,
        "avg_win": round(total_win_pnl / len(wins), 2) if wins else 0,
        "avg_loss": round(-total_loss_pnl / len(losses), 2) if losses else 0,
        "total_pnl": round(sum(t["pnl"] or 0 for t in closed), 2),
        "equity_curve": [
            {"timestamp": r["timestamp"], "balance": r["balance"]}
            for r in rows_to_dicts(status_rows)
        ],
        "trades": closed,
    }


# --- OHLCV ---

@app.get("/api/ohlcv")
def get_ohlcv(symbol: str = "ETHUSDT", timeframe: str = "1h", limit: int = 100):
    try:
        import ccxt

        exchange = ccxt.binance({"enableRateLimit": True})
        exchange.enable_demo_trading(True)
        # Accept both ETHUSDT and ETH/USDT inputs.
        if "/" in symbol:
            formatted = symbol
        elif symbol.endswith("USDT"):
            formatted = f"{symbol[:-4]}/USDT"
        else:
            formatted = symbol
        ohlcv = exchange.fetch_ohlcv(formatted, timeframe, limit=limit)
        result = []
        for c in ohlcv:
            result.append(
                {
                    "time": c[0],
                    "open": c[1],
                    "high": c[2],
                    "low": c[3],
                    "close": c[4],
                    "volume": c[5],
                }
            )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Risk ---

@app.get("/api/risk")
def get_risk():
    conn = get_db()
    latest = conn.execute(
        "SELECT * FROM bot_status ORDER BY id DESC LIMIT 1"
    ).fetchone()
    conn.close()

    balance = dict(latest)["balance"] if latest else Config.INITIAL_BALANCE
    daily_loss = dict(latest).get("daily_loss", 0) if latest else 0
    daily_limit = balance * Config.DAILY_LOSS_LIMIT_PERCENT

    return {
        "balance": balance,
        "daily_loss": daily_loss,
        "daily_limit": round(daily_limit, 2),
        "risk_usage": round(abs(daily_loss) / daily_limit * 100, 2) if daily_limit else 0,
        "stop_loss_percent": Config.STOP_LOSS_PERCENT * 100,
        "take_profit_percent": Config.TAKE_PROFIT_PERCENT * 100,
        "position_size_percent": Config.POSITION_SIZE_PERCENT * 100,
        "daily_loss_limit_percent": Config.DAILY_LOSS_LIMIT_PERCENT * 100,
        "can_trade": abs(daily_loss) < daily_limit,
    }


# --- Telegram log ---

@app.get("/api/telegram-log")
def get_telegram_log(limit: int = 50):
    log_path = ROOT / "logs" / "alerts.log"
    if not log_path.exists():
        return []
    lines = log_path.read_text(encoding="utf-8", errors="ignore").strip().split("\n")
    entries = []
    for line in lines[-limit:]:
        parts = line.split(" - ", 3)
        if len(parts) >= 4:
            entries.append(
                {"timestamp": parts[0], "level": parts[2], "message": parts[3]}
            )
    return list(reversed(entries))


# --- System health ---

@app.get("/api/health")
def get_health():
    import requests

    # API check
    api_ok = False
    api_latency = 0
    try:
        if Config.TESTNET:
            url = "https://testnet.binance.vision/api/v3/time"
        elif Config.DEMO_MODE:
            url = "https://demo-api.binance.com/api/v3/time"
        else:
            url = "https://api.binance.com/api/v3/time"
        start = datetime.now()
        r = requests.get(url, timeout=5)
        api_latency = (datetime.now() - start).total_seconds() * 1000
        api_ok = r.status_code == 200
    except Exception:
        pass

    # DB check
    db_ok = False
    try:
        conn = get_db()
        conn.execute("SELECT 1")
        conn.close()
        db_ok = True
    except Exception:
        pass

    # Bot check
    bot_running = bot_process is not None and bot_process.poll() is None

    # Error log
    errors = []
    log_path = ROOT / "logs" / "trading.log"
    if log_path.exists():
        lines = log_path.read_text(encoding="utf-8", errors="ignore").strip().split("\n")
        for line in lines[-200:]:
            if "ERROR" in line or "CRITICAL" in line:
                errors.append(line)

    return {
        "api_connected": api_ok,
        "api_latency_ms": round(api_latency, 1),
        "database_connected": db_ok,
        "bot_running": bot_running,
        "bot_pid": bot_process.pid if bot_running else None,
        "uptime": str(datetime.now()),
        "recent_errors": errors[-20:],
    }


# --- Bot controls ---

@app.post("/api/bot/start")
def api_start_bot():
    return start_bot()


@app.post("/api/bot/stop")
def api_stop_bot():
    return stop_bot()


@app.get("/api/bot/status")
def api_bot_status():
    running = bot_process is not None and bot_process.poll() is None
    return {
        "running": running,
        "pid": bot_process.pid if running else None,
    }


# --- Settings ---

@app.get("/api/settings")
def get_settings():
    return {
        "trading_symbol": Config.TRADING_SYMBOL,
        "timeframe": Config.TIMEFRAME,
        "stop_loss_percent": Config.STOP_LOSS_PERCENT * 100,
        "take_profit_percent": Config.TAKE_PROFIT_PERCENT * 100,
        "position_size_percent": Config.POSITION_SIZE_PERCENT * 100,
        "daily_loss_limit_percent": Config.DAILY_LOSS_LIMIT_PERCENT * 100,
        "initial_balance": Config.INITIAL_BALANCE,
        "demo_mode": Config.DEMO_MODE,
        "testnet": Config.TESTNET,
        "ma_short": Config.MA_SHORT,
        "ma_long": Config.MA_LONG,
    }


@app.post("/api/settings")
def update_settings(settings: SettingsUpdate):
    updated = {}
    if settings.stop_loss_percent is not None:
        Config.STOP_LOSS_PERCENT = settings.stop_loss_percent / 100
        updated["stop_loss_percent"] = settings.stop_loss_percent
    if settings.take_profit_percent is not None:
        Config.TAKE_PROFIT_PERCENT = settings.take_profit_percent / 100
        updated["take_profit_percent"] = settings.take_profit_percent
    if settings.position_size_percent is not None:
        Config.POSITION_SIZE_PERCENT = settings.position_size_percent / 100
        updated["position_size_percent"] = settings.position_size_percent
    if settings.daily_loss_limit_percent is not None:
        Config.DAILY_LOSS_LIMIT_PERCENT = settings.daily_loss_limit_percent / 100
        updated["daily_loss_limit_percent"] = settings.daily_loss_limit_percent
    return {"status": "updated", "updated": updated}


# --- Manual order ---

@app.post("/api/manual-order")
def manual_order(order: ManualOrder):
    try:
        from src.binance_api import binance_api

        price = binance_api.get_current_price(order.symbol)
        if not price:
            raise HTTPException(status_code=500, detail="Could not fetch price")

        balance = binance_api.get_balance()
        if not balance:
            raise HTTPException(status_code=500, detail="Could not fetch balance")

        capital = balance * Config.POSITION_SIZE_PERCENT
        size = capital / price

        order_id = binance_api.place_order(
            order.symbol, order.side, size, order_type="market"
        )
        return {
            "status": "executed",
            "order_id": order_id,
            "side": order.side,
            "price": price,
            "size": size,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- P&L Heatmap ---

@app.get("/api/heatmap")
def get_heatmap():
    conn = get_db()
    closed = conn.execute(
        "SELECT timestamp, pnl FROM trades WHERE status='closed'"
    ).fetchall()
    conn.close()

    heatmap = {}
    for t in closed:
        try:
            dt = datetime.fromisoformat(t["timestamp"])
            day = dt.strftime("%A")
            hour = dt.hour
            key = f"{day}-{hour}"
            if key not in heatmap:
                heatmap[key] = 0
            heatmap[key] += t["pnl"] or 0
        except Exception:
            pass

    return heatmap


# --- WebSocket endpoint ---

@app.websocket("/ws/prices")
async def websocket_prices(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)


# ---------- Entry point ----------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
