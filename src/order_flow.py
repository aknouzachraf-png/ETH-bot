"""
Order Flow Analysis Module
Analyzes Binance order book & trade history to classify market participants:
  - Market Makers (MM): uniform small orders, balanced buy/sell, constant flow
  - Real Traders: varied sizes, directional, clustered in time
  - Whales: large orders > 3x average
  - Bots: rapid-fire small orders at regular intervals

Uses:
  1. Volume Delta (taker buy vs sell pressure)
  2. Large Trade Detection (whale activity)
  3. Order Book Imbalance (bid vs ask depth)
  4. Trade Clustering (burst detection)
"""

import time
import threading
import numpy as np
from collections import deque
from datetime import datetime
from config.logger import trading_logger


class OrderFlowAnalyzer:
    def __init__(self, symbol="ETHUSDT"):
        self.symbol = symbol
        self.symbol_formatted = symbol.replace("USDT", "/USDT")

        # Rolling windows of recent trades (last 500)
        self.recent_trades = deque(maxlen=2000)
        # Snapshot of latest order book
        self.order_book = {"bids": [], "asks": [], "timestamp": 0}
        # Rolling analysis results
        self.latest_analysis = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Data collection (called from API server or bot)
    # ------------------------------------------------------------------

    def ingest_trade(self, trade: dict):
        """Add a single trade from the WebSocket stream.
        trade keys: price, qty, time, is_buyer_maker (bool)
        """
        with self._lock:
            self.recent_trades.append(trade)

    def ingest_order_book(self, book: dict):
        """Snapshot order book: {bids: [[price, qty],...], asks: [[price, qty],...]}"""
        with self._lock:
            self.order_book = {
                "bids": book.get("bids", []),
                "asks": book.get("asks", []),
                "timestamp": time.time(),
            }

    def fetch_from_exchange(self, exchange):
        """Pull order book + recent trades from ccxt exchange."""
        try:
            book = exchange.fetch_order_book(self.symbol_formatted, limit=50)
            self.ingest_order_book(book)
        except Exception as e:
            trading_logger.warning(f"Order flow: failed to fetch order book: {e}")

        try:
            trades = exchange.fetch_trades(self.symbol_formatted, limit=500)
            with self._lock:
                for t in trades:
                    self.recent_trades.append({
                        "price": float(t["price"]),
                        "qty": float(t["amount"]),
                        "time": t["timestamp"],
                        "is_buyer_maker": t.get("side") == "sell",  # taker was seller
                    })
        except Exception as e:
            trading_logger.warning(f"Order flow: failed to fetch trades: {e}")

    # ------------------------------------------------------------------
    # Analysis methods
    # ------------------------------------------------------------------

    def analyze(self) -> dict:
        """Run full analysis, return dict with all metrics."""
        with self._lock:
            trades = list(self.recent_trades)
            book = dict(self.order_book)

        if len(trades) < 10:
            return {"ready": False, "reason": "Not enough trades yet"}

        result = {
            "ready": True,
            "timestamp": datetime.now().isoformat(),
            "trade_count": len(trades),
        }

        # 1. Volume Delta
        result.update(self._volume_delta(trades))

        # 2. Trade classification
        result.update(self._classify_trades(trades))

        # 3. Order Book Imbalance
        result.update(self._order_book_imbalance(book))

        # 4. Trade clustering / burst detection
        result.update(self._trade_clustering(trades))

        # 5. Combined signal
        result.update(self._combined_signal(result))

        self.latest_analysis = result
        return result

    def _volume_delta(self, trades: list) -> dict:
        """Taker buy volume vs taker sell volume."""
        taker_buy_vol = 0.0
        taker_sell_vol = 0.0
        taker_buy_count = 0
        taker_sell_count = 0

        for t in trades:
            qty = t["qty"]
            if t["is_buyer_maker"]:
                # buyer was maker → taker was SELLER
                taker_sell_vol += qty
                taker_sell_count += 1
            else:
                # buyer was taker → aggressive BUY
                taker_buy_vol += qty
                taker_buy_count += 1

        total_vol = taker_buy_vol + taker_sell_vol
        delta = taker_buy_vol - taker_sell_vol
        delta_pct = (delta / total_vol * 100) if total_vol > 0 else 0

        return {
            "taker_buy_vol": round(taker_buy_vol, 4),
            "taker_sell_vol": round(taker_sell_vol, 4),
            "taker_buy_count": taker_buy_count,
            "taker_sell_count": taker_sell_count,
            "volume_delta": round(delta, 4),
            "volume_delta_pct": round(delta_pct, 2),
            "buy_pressure": round(
                taker_buy_vol / total_vol * 100 if total_vol > 0 else 50, 2
            ),
        }

    def _classify_trades(self, trades: list) -> dict:
        """Classify each trade as whale / real / market_maker / bot."""
        sizes = np.array([t["qty"] for t in trades])
        prices = np.array([t["price"] for t in trades])

        if len(sizes) == 0:
            return {"classifications": {}, "whale_trades": 0}

        avg_size = float(np.mean(sizes))
        std_size = float(np.std(sizes))
        median_size = float(np.median(sizes))

        whale_threshold = avg_size + 3 * std_size  # > 3 sigma
        bot_threshold = median_size * 0.3  # very small uniform orders

        whales = []
        real = []
        market_makers = []
        bots = []

        for t in trades:
            qty = t["qty"]
            if qty >= whale_threshold:
                whales.append(t)
            elif qty <= bot_threshold:
                # Check if it's a MM (both sides) or bot (one side)
                bots.append(t)
            else:
                real.append(t)

        # Further classify bots vs MMs: MMs have very regular intervals
        # and trade on both sides
        mm_trades = []
        bot_trades = []
        if len(bots) > 5:
            buy_small = sum(1 for t in bots if not t["is_buyer_maker"])
            sell_small = sum(1 for t in bots if t["is_buyer_maker"])
            ratio = min(buy_small, sell_small) / max(buy_small, sell_small, 1)
            if ratio > 0.4:
                # balanced → market makers
                mm_trades = bots
            else:
                bot_trades = bots
        else:
            bot_trades = bots

        whale_vol = sum(t["qty"] for t in whales)
        real_vol = sum(t["qty"] for t in real)
        mm_vol = sum(t["qty"] for t in mm_trades)
        bot_vol = sum(t["qty"] for t in bot_trades)
        total_vol = whale_vol + real_vol + mm_vol + bot_vol

        # Whale individual trades for display
        whale_details = []
        for t in whales[-20:]:  # last 20 whales
            whale_details.append({
                "price": t["price"],
                "qty": round(t["qty"], 4),
                "value_usd": round(t["price"] * t["qty"], 2),
                "side": "SELL" if t["is_buyer_maker"] else "BUY",
                "time": t.get("time", 0),
            })

        return {
            "avg_trade_size": round(avg_size, 6),
            "median_trade_size": round(median_size, 6),
            "whale_threshold": round(whale_threshold, 6),
            "classifications": {
                "whale": {"count": len(whales), "volume": round(whale_vol, 4),
                          "pct": round(whale_vol / total_vol * 100 if total_vol > 0 else 0, 2)},
                "real": {"count": len(real), "volume": round(real_vol, 4),
                         "pct": round(real_vol / total_vol * 100 if total_vol > 0 else 0, 2)},
                "market_maker": {"count": len(mm_trades), "volume": round(mm_vol, 4),
                                 "pct": round(mm_vol / total_vol * 100 if total_vol > 0 else 0, 2)},
                "bot": {"count": len(bot_trades), "volume": round(bot_vol, 4),
                        "pct": round(bot_vol / total_vol * 100 if total_vol > 0 else 0, 2)},
            },
            "whale_trades": whale_details,
            "real_trade_ratio": round(
                (real_vol + whale_vol) / total_vol * 100 if total_vol > 0 else 0, 2
            ),
        }

    def _order_book_imbalance(self, book: dict) -> dict:
        """Bid vs Ask depth imbalance in top levels."""
        bids = book.get("bids", [])
        asks = book.get("asks", [])

        if not bids or not asks:
            return {
                "book_bid_vol": 0, "book_ask_vol": 0,
                "book_imbalance_pct": 0, "book_spread_pct": 0,
                "book_levels": 0,
                "bid_walls": [], "ask_walls": [],
            }

        # Use top 20 levels
        top_bids = bids[:20] if len(bids) >= 20 else bids
        top_asks = asks[:20] if len(asks) >= 20 else asks

        bid_vol = sum(float(b[1]) for b in top_bids)
        ask_vol = sum(float(a[1]) for a in top_asks)
        total = bid_vol + ask_vol

        imbalance = ((bid_vol - ask_vol) / total * 100) if total > 0 else 0

        best_bid = float(bids[0][0])
        best_ask = float(asks[0][0])
        spread_pct = ((best_ask - best_bid) / best_bid * 100) if best_bid > 0 else 0

        # Detect walls (single level with > 5x avg volume)
        avg_bid_size = bid_vol / len(top_bids) if top_bids else 1
        avg_ask_size = ask_vol / len(top_asks) if top_asks else 1

        bid_walls = [
            {"price": float(b[0]), "qty": round(float(b[1]), 4),
             "value_usd": round(float(b[0]) * float(b[1]), 2)}
            for b in top_bids if float(b[1]) > avg_bid_size * 5
        ][:5]
        ask_walls = [
            {"price": float(a[0]), "qty": round(float(a[1]), 4),
             "value_usd": round(float(a[0]) * float(a[1]), 2)}
            for a in top_asks if float(a[1]) > avg_ask_size * 5
        ][:5]

        return {
            "book_bid_vol": round(bid_vol, 4),
            "book_ask_vol": round(ask_vol, 4),
            "book_imbalance_pct": round(imbalance, 2),
            "book_spread_pct": round(spread_pct, 6),
            "book_levels": len(top_bids) + len(top_asks),
            "best_bid": best_bid,
            "best_ask": best_ask,
            "bid_walls": bid_walls,
            "ask_walls": ask_walls,
        }

    def _trade_clustering(self, trades: list) -> dict:
        """Detect bursts of trading activity."""
        if len(trades) < 20:
            return {"burst_active": False, "trades_per_second": 0}

        times = sorted([t["time"] for t in trades if t.get("time")])
        if len(times) < 2:
            return {"burst_active": False, "trades_per_second": 0}

        # Trades per second over last 60 seconds
        now_ms = times[-1]
        recent_60s = [t for t in times if t > now_ms - 60000]
        tps = len(recent_60s) / 60.0

        # Compare to overall rate
        total_span = (times[-1] - times[0]) / 1000.0
        avg_tps = len(times) / total_span if total_span > 0 else 0

        burst_active = tps > avg_tps * 2 and tps > 3  # 2x normal + at least 3/s

        # Volume in last 60s vs average
        recent_trades = [t for t in trades if t.get("time", 0) > now_ms - 60000]
        recent_vol = sum(t["qty"] for t in recent_trades)

        return {
            "trades_per_second": round(tps, 2),
            "avg_trades_per_second": round(avg_tps, 2),
            "burst_active": burst_active,
            "last_60s_volume": round(recent_vol, 4),
            "last_60s_trades": len(recent_trades),
        }

    def _combined_signal(self, data: dict) -> dict:
        """
        Combine all filters into a single 'real_activity' signal.
        Returns True = real trading is happening, safe to trade.
        """
        score = 0
        reasons = []

        # Filter 1: Volume Delta — strong directional pressure
        delta_pct = abs(data.get("volume_delta_pct", 0))
        if delta_pct > 10:
            score += 1
            direction = "BUY" if data.get("volume_delta_pct", 0) > 0 else "SELL"
            reasons.append(f"Strong {direction} pressure ({delta_pct:.1f}%)")

        # Filter 2: Real trade ratio (whales + real > 40% of volume)
        real_ratio = data.get("real_trade_ratio", 0)
        if real_ratio > 40:
            score += 1
            reasons.append(f"Real trades dominate ({real_ratio:.1f}%)")

        # Filter 3: Order book imbalance > 15%
        book_imb = abs(data.get("book_imbalance_pct", 0))
        if book_imb > 15:
            score += 1
            side = "BID" if data.get("book_imbalance_pct", 0) > 0 else "ASK"
            reasons.append(f"Book imbalance toward {side} ({book_imb:.1f}%)")

        # Filter 4: Burst activity
        if data.get("burst_active", False):
            score += 1
            reasons.append(f"Trading burst detected ({data.get('trades_per_second', 0):.1f} trades/s)")

        # Filter 5: Whale activity present
        whale_data = data.get("classifications", {}).get("whale", {})
        if whale_data.get("count", 0) > 0:
            score += 1
            reasons.append(f"{whale_data['count']} whale trades detected")

        # Need at least 2 out of 5 to confirm real activity
        real_activity = score >= 2

        # Determine dominant direction
        vd = data.get("volume_delta_pct", 0)
        bi = data.get("book_imbalance_pct", 0)
        if vd > 5 and bi > 5:
            flow_direction = "BULLISH"
        elif vd < -5 and bi < -5:
            flow_direction = "BEARISH"
        else:
            flow_direction = "NEUTRAL"

        return {
            "flow_score": score,
            "flow_max_score": 5,
            "real_activity": real_activity,
            "flow_direction": flow_direction,
            "flow_reasons": reasons,
        }

    # ------------------------------------------------------------------
    # Trading engine interface
    # ------------------------------------------------------------------

    def should_trade(self) -> tuple[bool, str]:
        """Called by trading engine before entering a position."""
        analysis = self.latest_analysis
        if not analysis.get("ready", False):
            return False, "Order flow data not ready"

        if not analysis.get("real_activity", False):
            return False, f"No real activity (score {analysis.get('flow_score', 0)}/5)"

        return True, f"Real activity confirmed ({analysis.get('flow_score', 0)}/5): {', '.join(analysis.get('flow_reasons', []))}"

    def get_flow_direction(self) -> str:
        """Returns BULLISH / BEARISH / NEUTRAL."""
        return self.latest_analysis.get("flow_direction", "NEUTRAL")


# Global instance
order_flow = OrderFlowAnalyzer()
