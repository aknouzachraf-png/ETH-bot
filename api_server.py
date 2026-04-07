"""FastAPI backend for the trading bot dashboard."""
import os
import sys
import json
import asyncio
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from pydantic import BaseModel

# Add project root to path
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from config.config import Config
from config.logger import trading_logger
from src.order_flow import order_flow
from src.mtf_scanner import mtf_scanner

# ---------- Load persisted settings from DB ----------

def _load_persisted_settings():
    """Load settings saved in DB and apply to Config on startup."""
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
        cursor = conn.execute("SELECT key, value FROM settings")
        rows = cursor.fetchall()
        conn.close()
        
        settings_map = {
            'stop_loss_percent': lambda v: setattr(Config, 'STOP_LOSS_PERCENT', float(v)),
            'take_profit_percent': lambda v: setattr(Config, 'TAKE_PROFIT_PERCENT', float(v)),
            'position_size_percent': lambda v: setattr(Config, 'POSITION_SIZE_PERCENT', float(v)),
            'daily_loss_limit_percent': lambda v: setattr(Config, 'DAILY_LOSS_LIMIT_PERCENT', float(v)),
            'timeframe': lambda v: setattr(Config, 'TIMEFRAME', v),
            'initial_balance': lambda v: setattr(Config, 'INITIAL_BALANCE', float(v)),
        }
        
        for row in rows:
            key, value = row['key'], row['value']
            if key in settings_map:
                settings_map[key](value)
        
        if rows:
            trading_logger.info(f"Loaded {len(rows)} persisted settings from DB")
    except Exception as e:
        trading_logger.warning(f"Could not load persisted settings: {e}")

# ---------- Database helpers ----------

DB_PATH = Config.DATABASE_PATH

# Apply persisted settings before anything else
_load_persisted_settings()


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


def _find_bot_pid() -> int | None:
    """Find any running bot_service.py process (even if started outside the API)."""
    try:
        import os
        result = subprocess.run(
            ["pgrep", "-f", "bot_service.py"],
            capture_output=True, text=True, timeout=3
        )
        pids = [int(p) for p in result.stdout.strip().split() if p.isdigit()]
        # Exclude our own PID
        pids = [p for p in pids if p != os.getpid()]
        return pids[0] if pids else None
    except Exception:
        return None


def _is_bot_running() -> tuple[bool, int | None]:
    """Check if the bot is running — via managed process OR external process."""
    global bot_process
    # 1. Check managed subprocess
    if bot_process and bot_process.poll() is None:
        return True, bot_process.pid
    # 2. Check any external bot_service.py process
    ext_pid = _find_bot_pid()
    if ext_pid:
        return True, ext_pid
    return False, None


def start_bot():
    global bot_process
    running, pid = _is_bot_running()
    if running:
        return {"status": "already_running", "pid": pid}
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    bot_process = subprocess.Popen(
        [sys.executable, str(ROOT / "bot_service.py")],
        cwd=str(ROOT),
        **kwargs,
    )
    return {"status": "started", "pid": bot_process.pid}


def stop_bot():
    global bot_process
    import os
    # 1. Stop managed subprocess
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
    # 2. Stop any external bot_service.py process
    ext_pid = _find_bot_pid()
    if ext_pid:
        try:
            os.kill(ext_pid, signal.SIGTERM)
            return {"status": "stopped", "pid": ext_pid}
        except ProcessLookupError:
            pass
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


async def binance_orderflow_feed():
    """Stream live trade + depth data for order flow analysis."""
    import websockets as ws_lib

    url = "wss://stream.binance.com:9443/ws/ethusdt@aggTrade/ethusdt@depth20@100ms"
    while True:
        try:
            async with ws_lib.connect(url) as websocket:
                trading_logger.info("WebSocket connected to order flow stream")
                async for message in websocket:
                    data = json.loads(message)
                    event = data.get("e", "")

                    if event == "aggTrade":
                        order_flow.ingest_trade({
                            "price": float(data["p"]),
                            "qty": float(data["q"]),
                            "time": int(data["T"]),
                            "is_buyer_maker": data["m"],
                        })
                        # Broadcast to dashboard
                        await manager.broadcast({
                            "type": "trade",
                            "price": float(data["p"]),
                            "qty": float(data["q"]),
                            "side": "SELL" if data["m"] else "BUY",
                            "time": int(data["T"]),
                        })

                    elif "lastUpdateId" in data:
                        # Partial book depth stream (depth20@100ms)
                        order_flow.ingest_order_book({
                            "bids": data.get("bids", []),
                            "asks": data.get("asks", []),
                        })
        except Exception as e:
            trading_logger.warning(f"Order flow WS reconnecting: {e}")
            await asyncio.sleep(3)


async def orderflow_analysis_loop():
    """Periodically run order flow analysis and broadcast results."""
    while True:
        try:
            analysis = order_flow.analyze()
            if analysis.get("ready"):
                await manager.broadcast({"type": "orderflow", **analysis})
        except Exception as e:
            trading_logger.warning(f"Order flow analysis error: {e}")
        await asyncio.sleep(5)  # analyze every 5 seconds


# ---------- App lifecycle ----------

@asynccontextmanager
async def lifespan(app: FastAPI):
    task1 = asyncio.create_task(binance_ws_feed())
    task2 = asyncio.create_task(binance_orderflow_feed())
    task3 = asyncio.create_task(orderflow_analysis_loop())
    yield
    task1.cancel()
    task2.cancel()
    task3.cancel()


# ---------- FastAPI app ----------

app = FastAPI(title="Trading Bot API", version="1.0.0", lifespan=lifespan)

# ---------- API Key auth middleware ----------

API_KEY = os.getenv("API_SECRET_KEY", "")


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Reject requests without a valid X-API-Key header (when API_SECRET_KEY is set)."""

    async def dispatch(self, request: Request, call_next):
        # Skip auth for: health probe, CORS preflight, WebSocket upgrade
        if (
            not API_KEY
            or request.url.path == "/api/health"
            or request.method == "OPTIONS"
            or request.headers.get("upgrade", "").lower() == "websocket"
        ):
            return await call_next(request)

        key = request.headers.get("x-api-key", "")
        if key != API_KEY:
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "Invalid or missing API key"}, status_code=401)

        return await call_next(request)


app.add_middleware(APIKeyMiddleware)

# ---------- CORS ----------

_cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors_origins.split(",")],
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
    timeframe: str | None = None
    initial_balance: float | None = None


class ManualOrder(BaseModel):
    side: str  # "buy" or "sell"
    symbol: str = "ETHUSDT"


class BacktestRequest(BaseModel):
    timeframe: str = "1h"
    days: int = 90
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None
    position_size_pct: float | None = None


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

    bot_running, _ = _is_bot_running()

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
    trades = rows_to_dicts(rows)
    for t in trades:
        t["side"] = t.get("trade_type", "buy")
        t["symbol"] = "ETHUSDT"
    return trades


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
    bot_running, _ = _is_bot_running()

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
    running, pid = _is_bot_running()
    return {
        "running": running,
        "pid": pid,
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
    persist = {}
    if settings.stop_loss_percent is not None:
        Config.STOP_LOSS_PERCENT = settings.stop_loss_percent / 100
        updated["stop_loss_percent"] = settings.stop_loss_percent
        persist["stop_loss_percent"] = Config.STOP_LOSS_PERCENT
    if settings.take_profit_percent is not None:
        Config.TAKE_PROFIT_PERCENT = settings.take_profit_percent / 100
        updated["take_profit_percent"] = settings.take_profit_percent
        persist["take_profit_percent"] = Config.TAKE_PROFIT_PERCENT
    if settings.position_size_percent is not None:
        Config.POSITION_SIZE_PERCENT = settings.position_size_percent / 100
        updated["position_size_percent"] = settings.position_size_percent
        persist["position_size_percent"] = Config.POSITION_SIZE_PERCENT
    if settings.daily_loss_limit_percent is not None:
        Config.DAILY_LOSS_LIMIT_PERCENT = settings.daily_loss_limit_percent / 100
        updated["daily_loss_limit_percent"] = settings.daily_loss_limit_percent
        persist["daily_loss_limit_percent"] = Config.DAILY_LOSS_LIMIT_PERCENT
    if settings.timeframe is not None:
        valid_tf = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M"]
        if settings.timeframe not in valid_tf:
            raise HTTPException(status_code=400, detail=f"Invalid timeframe. Must be one of: {valid_tf}")
        Config.TIMEFRAME = settings.timeframe
        updated["timeframe"] = settings.timeframe
        persist["timeframe"] = settings.timeframe
    if settings.initial_balance is not None:
        Config.INITIAL_BALANCE = settings.initial_balance
        updated["initial_balance"] = settings.initial_balance
        persist["initial_balance"] = settings.initial_balance
    
    # Persist to DB
    if persist:
        try:
            conn = get_db()
            for key, value in persist.items():
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, str(value), datetime.now().isoformat())
                )
            conn.commit()
            conn.close()
        except Exception as e:
            trading_logger.warning(f"Failed to persist settings: {e}")
    
    return {"status": "updated", "updated": updated}


# --- Manual order ---

@app.post("/api/manual-order")
def manual_order(order: ManualOrder):
    try:
        from src.binance_api import binance_api

        price = binance_api.get_current_price(order.symbol)
        if not price:
            raise HTTPException(status_code=500, detail="Could not fetch price")

        if order.side.lower() == "sell":
            # Sell: find the latest open trade, close it in DB
            conn = get_db()
            open_trade = conn.execute(
                "SELECT * FROM trades WHERE status='open' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            conn.close()
            if not open_trade:
                raise HTTPException(status_code=400, detail="No open position to sell")

            open_trade = dict(open_trade)
            size = open_trade["size"]
            entry_price = open_trade["entry_price"]
            trade_id = open_trade["id"]

            # Try exchange sell (non-blocking if it fails)
            order_id = binance_api.place_order(order.symbol, "sell", size, order_type="market")

            # Calculate PnL and close in DB
            pnl = (price - entry_price) * size
            pnl_percent = ((price - entry_price) / entry_price) * 100
            exit_fee = price * size * 0.001
            entry_time = datetime.fromisoformat(open_trade["timestamp"])
            duration_hours = (datetime.now() - entry_time).total_seconds() / 3600

            db_conn = get_db()
            db_conn.execute(
                """UPDATE trades
                   SET exit_price=?, pnl=?, pnl_percent=?, exit_fee=?, duration_hours=?, status='closed'
                   WHERE id=?""",
                (price, pnl, pnl_percent, exit_fee, duration_hours, trade_id),
            )
            db_conn.commit()
            db_conn.close()

            return {
                "status": "executed",
                "order_id": order_id,
                "side": "sell",
                "price": price,
                "size": size,
                "pnl": round(pnl, 2),
                "trade_id": trade_id,
            }
        else:
            # Buy: use position size percent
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


# --- Open positions ---

@app.get("/api/positions")
def get_positions():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM trades WHERE status='open' ORDER BY id DESC"
    ).fetchall()
    conn.close()
    trades = rows_to_dicts(rows)
    for t in trades:
        t["side"] = t.get("trade_type", "BUY")
        t["symbol"] = "ETHUSDT"
    return trades


# --- Close position ---

@app.post("/api/close-position/{trade_id}")
def close_position(trade_id: int):
    try:
        from src.binance_api import binance_api

        conn = get_db()
        trade = conn.execute(
            "SELECT * FROM trades WHERE id=? AND status='open'", (trade_id,)
        ).fetchone()
        conn.close()

        if not trade:
            raise HTTPException(status_code=404, detail="Open trade not found")

        trade = dict(trade)
        price = binance_api.get_current_price("ETHUSDT")
        if not price:
            raise HTTPException(status_code=500, detail="Could not fetch price")

        size = trade["size"]
        entry_price = trade["entry_price"]

        # Try to place sell order on exchange, but don't block if it fails
        order_id = binance_api.place_order("ETHUSDT", "sell", size, order_type="market")

        # Calculate PnL
        pnl = (price - entry_price) * size
        pnl_percent = ((price - entry_price) / entry_price) * 100
        exit_fee = price * size * Config.FEE_RATE if hasattr(Config, 'FEE_RATE') else price * size * 0.001
        entry_time = datetime.fromisoformat(trade["timestamp"])
        duration_hours = (datetime.now() - entry_time).total_seconds() / 3600

        # Update trade in DB
        db_conn = get_db()
        db_conn.execute(
            """UPDATE trades
               SET exit_price=?, pnl=?, pnl_percent=?, exit_fee=?, duration_hours=?, status='closed'
               WHERE id=?""",
            (price, pnl, pnl_percent, exit_fee, duration_hours, trade_id),
        )
        db_conn.commit()
        db_conn.close()

        return {
            "status": "closed",
            "trade_id": trade_id,
            "order_id": order_id,
            "exchange_sold": order_id is not None,
            "entry_price": entry_price,
            "exit_price": price,
            "size": size,
            "pnl": round(pnl, 2),
            "pnl_percent": round(pnl_percent, 2),
            "duration_hours": round(duration_hours, 2),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Sync with Binance ---

@app.get("/api/sync")
def sync_with_binance():
    """Fetch real balances, positions & open orders from Binance and compare with DB."""
    try:
        from src.binance_api import binance_api

        # 1. Full balance from exchange
        all_balances = binance_api.get_full_balance()
        if all_balances is None:
            raise HTTPException(status_code=500, detail="Could not fetch balance from Binance")

        usdt = all_balances.get("USDT", {"total": 0, "free": 0, "used": 0})
        eth = all_balances.get("ETH", {"total": 0, "free": 0, "used": 0})

        # 2. Current ETH price
        eth_price = binance_api.get_current_price("ETHUSDT") or 0
        eth_value_usd = eth["total"] * eth_price

        # 3. Open orders on exchange
        open_orders = binance_api.get_open_positions() or []
        exchange_orders = []
        for o in open_orders:
            exchange_orders.append({
                "id": o.get("id"),
                "side": o.get("side", "").upper(),
                "price": o.get("price"),
                "amount": o.get("amount"),
                "status": o.get("status"),
                "type": o.get("type"),
                "timestamp": o.get("datetime"),
            })

        # 4. DB open positions
        conn = get_db()
        db_open = conn.execute(
            "SELECT * FROM trades WHERE status='open' ORDER BY id DESC"
        ).fetchall()
        db_latest_status = conn.execute(
            "SELECT balance FROM bot_status ORDER BY id DESC LIMIT 1"
        ).fetchone()
        conn.close()

        db_positions = []
        for t in rows_to_dicts(db_open):
            unrealized_pnl = (eth_price - t["entry_price"]) * t["size"] if eth_price else 0
            db_positions.append({
                "trade_id": t["id"],
                "entry_price": t["entry_price"],
                "size": t["size"],
                "stop_loss": t["stop_loss"],
                "take_profit": t["take_profit"],
                "current_price": eth_price,
                "unrealized_pnl": round(unrealized_pnl, 2),
                "unrealized_pnl_pct": round(((eth_price - t["entry_price"]) / t["entry_price"]) * 100, 2) if eth_price and t["entry_price"] else 0,
                "timestamp": t["timestamp"],
            })

        db_balance = dict(db_latest_status)["balance"] if db_latest_status else Config.INITIAL_BALANCE

        # 5. Check sync status
        total_portfolio_usd = usdt["total"] + eth_value_usd
        has_eth_on_exchange = eth["total"] > 0.0001
        has_open_in_db = len(db_positions) > 0

        sync_issues = []
        if has_eth_on_exchange and not has_open_in_db:
            sync_issues.append(f"ETH held on exchange ({eth['total']:.4f}) but no open position in DB")
        if has_open_in_db and not has_eth_on_exchange:
            sync_issues.append(f"Open position in DB but no ETH on exchange")
        if abs(db_balance - usdt["total"]) > 10 and not has_open_in_db:
            sync_issues.append(f"Balance mismatch: DB=${db_balance:.2f} vs Exchange=${usdt['total']:.2f}")

        return {
            "exchange": {
                "usdt": usdt,
                "eth": {**eth, "price": eth_price, "value_usd": round(eth_value_usd, 2)},
                "total_portfolio_usd": round(total_portfolio_usd, 2),
                "all_assets": {k: v for k, v in all_balances.items() if v["total"] > 0.0001},
                "open_orders": exchange_orders,
            },
            "bot": {
                "db_balance": db_balance,
                "open_positions": db_positions,
                "position_count": len(db_positions),
            },
            "sync": {
                "in_sync": len(sync_issues) == 0,
                "issues": sync_issues,
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Order Flow ---

@app.get("/api/orderflow")
def get_orderflow():
    """Get latest order flow analysis snapshot."""
    try:
        analysis = order_flow.analyze()
        return analysis
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/indicators")
def get_indicators():
    """Get current technical indicator values."""
    try:
        import ccxt
        from src.technical_analysis import ta as ta_instance
        
        exchange = ccxt.binance({"enableRateLimit": True, "timeout": 30000})
        
        eth_ohlcv = exchange.fetch_ohlcv("ETH/USDT", Config.TIMEFRAME, limit=200)
        btc_ohlcv = exchange.fetch_ohlcv("BTC/USDT", Config.TIMEFRAME, limit=200)
        
        def to_df(ohlcv):
            import pandas as pd
            return pd.DataFrame(ohlcv, columns=['time', 'open', 'high', 'low', 'close', 'volume'])
        
        eth_df = to_df(eth_ohlcv)
        btc_df = to_df(btc_ohlcv)
        
        eth_df = ta_instance.generate_signals(eth_df, btc_df)
        if eth_df is None:
            return {"error": "Could not generate indicators"}
        
        indicators = ta_instance.get_current_indicators(eth_df)
        signal = ta_instance.get_current_signal(eth_df)
        indicators['signal'] = signal
        indicators['signal_label'] = "BUY" if signal == 1 else "SELL" if signal == -1 else "NEUTRAL"
        
        return indicators
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- MTF Scanner ---

@app.get("/api/scanner")
def get_scanner():
    """Run multi-timeframe scan and return results."""
    try:
        best = mtf_scanner.run_full_scan()
        return mtf_scanner.get_scan_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- P&L Heatmap ---

@app.get("/api/quant-analysis")
def get_quant_analysis():
    """2-year ETH data, averages, 30-day price prediction & risk (Monte Carlo / GBM)."""
    try:
        import ccxt
        import numpy as np
        from datetime import timezone

        exchange = ccxt.binance({"enableRateLimit": True})
        exchange.enable_demo_trading(True)

        # Fetch ~2 years of daily candles (730 days)
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        two_years_ms = 730 * 24 * 60 * 60 * 1000
        since = now_ms - two_years_ms

        all_candles = []
        fetch_since = since
        while fetch_since < now_ms:
            batch = exchange.fetch_ohlcv("ETH/USDT", "1d", since=fetch_since, limit=1000)
            if not batch:
                break
            all_candles.extend(batch)
            fetch_since = batch[-1][0] + 86400000
            if len(batch) < 1000:
                break

        if len(all_candles) < 60:
            raise HTTPException(status_code=500, detail="Not enough historical data")

        closes = np.array([c[4] for c in all_candles], dtype=np.float64)
        highs = np.array([c[2] for c in all_candles], dtype=np.float64)
        lows = np.array([c[3] for c in all_candles], dtype=np.float64)
        volumes = np.array([c[5] for c in all_candles], dtype=np.float64)
        times = [c[0] for c in all_candles]

        current_price = float(closes[-1])

        # --- Moving Averages ---
        def sma(arr, n):
            if len(arr) < n:
                return None
            return float(np.mean(arr[-n:]))

        def ema(arr, n):
            if len(arr) < n:
                return None
            k = 2 / (n + 1)
            e = float(arr[0])
            for v in arr[1:]:
                e = v * k + e * (1 - k)
            return float(e)

        averages = {
            "sma_20": sma(closes, 20),
            "sma_50": sma(closes, 50),
            "sma_100": sma(closes, 100),
            "sma_200": sma(closes, 200),
            "ema_20": ema(closes, 20),
            "ema_50": ema(closes, 50),
            "ema_100": ema(closes, 100),
            "ema_200": ema(closes, 200),
        }

        # --- Daily log returns ---
        log_returns = np.diff(np.log(closes))
        mu = float(np.mean(log_returns))           # drift
        sigma = float(np.std(log_returns, ddof=1))  # volatility
        annual_volatility = sigma * np.sqrt(365)
        sharpe = (mu * 365) / (sigma * np.sqrt(365)) if sigma > 0 else 0

        # --- Monte Carlo Simulation (GBM) ---
        n_simulations = 10000
        n_days = 30
        rng = np.random.default_rng()
        # Geometric Brownian Motion: S(t) = S(0) * exp((mu - sigma^2/2)*t + sigma*W(t))
        drift_component = (mu - 0.5 * sigma ** 2) * n_days
        diffusion = sigma * np.sqrt(n_days) * rng.standard_normal(n_simulations)
        simulated_prices = current_price * np.exp(drift_component + diffusion)

        predicted_mean = float(np.mean(simulated_prices))
        predicted_median = float(np.median(simulated_prices))
        percentiles = {
            "p5": float(np.percentile(simulated_prices, 5)),
            "p10": float(np.percentile(simulated_prices, 10)),
            "p25": float(np.percentile(simulated_prices, 25)),
            "p50": float(np.percentile(simulated_prices, 50)),
            "p75": float(np.percentile(simulated_prices, 75)),
            "p90": float(np.percentile(simulated_prices, 90)),
            "p95": float(np.percentile(simulated_prices, 95)),
        }

        # --- Value at Risk (VaR) & CVaR ---
        returns_sim = (simulated_prices - current_price) / current_price
        var_95 = float(np.percentile(returns_sim, 5))       # 95% VaR (5th percentile of returns)
        var_99 = float(np.percentile(returns_sim, 1))       # 99% VaR
        cvar_95 = float(np.mean(returns_sim[returns_sim <= var_95]))  # Expected Shortfall

        # --- Max drawdown from historical data ---
        running_max = np.maximum.accumulate(closes)
        drawdowns = (closes - running_max) / running_max
        max_drawdown = float(np.min(drawdowns))

        # --- Probability of price going up/down ---
        prob_up = float(np.mean(simulated_prices > current_price))
        prob_down = 1 - prob_up

        # --- Historical daily data for chart (sampled) ---
        price_history = []
        step = max(1, len(times) // 365)
        for i in range(0, len(times), step):
            price_history.append({"time": times[i], "price": float(closes[i])})
        # Always include last point
        if price_history[-1]["time"] != times[-1]:
            price_history.append({"time": times[-1], "price": float(closes[-1])})

        # --- Distribution histogram for UI ---
        hist_counts, hist_edges = np.histogram(simulated_prices, bins=50)
        distribution = []
        for i in range(len(hist_counts)):
            distribution.append({
                "price": float((hist_edges[i] + hist_edges[i + 1]) / 2),
                "count": int(hist_counts[i]),
            })

        return {
            "current_price": current_price,
            "data_points": len(closes),
            "date_range": {"start": times[0], "end": times[-1]},
            "averages": averages,
            "statistics": {
                "daily_return_mean": mu,
                "daily_volatility": sigma,
                "annual_volatility": annual_volatility,
                "sharpe_ratio": sharpe,
                "max_drawdown": max_drawdown,
                "all_time_high": float(np.max(highs)),
                "all_time_low": float(np.min(lows)),
                "avg_volume": float(np.mean(volumes)),
            },
            "prediction_30d": {
                "mean": predicted_mean,
                "median": predicted_median,
                "percentiles": percentiles,
                "expected_change_pct": (predicted_mean - current_price) / current_price * 100,
            },
            "risk": {
                "var_95_pct": var_95 * 100,
                "var_99_pct": var_99 * 100,
                "cvar_95_pct": cvar_95 * 100,
                "prob_up": prob_up * 100,
                "prob_down": prob_down * 100,
                "highest_risk_price": float(percentiles["p5"]),
                "lowest_risk_price": float(percentiles["p95"]),
            },
            "price_history": price_history,
            "distribution": distribution,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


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


@app.post("/api/backtest")
def run_backtest(req: BacktestRequest):
    """Run a strategy backtest on historical data."""
    try:
        import ccxt
        from src.backtester import Backtester

        exchange = ccxt.binance({"enableRateLimit": True})
        exchange.enable_demo_trading(True)

        # Fetch historical data
        now_ms = int(datetime.now().timestamp() * 1000)
        since_ms = now_ms - (req.days * 24 * 60 * 60 * 1000)

        eth_candles = []
        btc_candles = []
        fetch_since = since_ms

        while fetch_since < now_ms:
            batch = exchange.fetch_ohlcv("ETH/USDT", req.timeframe, since=fetch_since, limit=1000)
            if not batch:
                break
            eth_candles.extend(batch)
            fetch_since = batch[-1][0] + 1
            if len(batch) < 1000:
                break

        fetch_since = since_ms
        while fetch_since < now_ms:
            batch = exchange.fetch_ohlcv("BTC/USDT", req.timeframe, since=fetch_since, limit=1000)
            if not batch:
                break
            btc_candles.extend(batch)
            fetch_since = batch[-1][0] + 1
            if len(batch) < 1000:
                break

        if len(eth_candles) < 60 or len(btc_candles) < 60:
            raise HTTPException(status_code=400, detail="Not enough historical data for backtest")

        backtester = Backtester(
            stop_loss_pct=req.stop_loss_pct / 100 if req.stop_loss_pct else None,
            take_profit_pct=req.take_profit_pct / 100 if req.take_profit_pct else None,
            position_size_pct=req.position_size_pct / 100 if req.position_size_pct else None,
        )

        results = backtester.run(eth_candles, btc_candles, req.timeframe)
        return results

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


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
