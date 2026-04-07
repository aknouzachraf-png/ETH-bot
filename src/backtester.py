"""Backtesting engine — runs the trading strategy on historical data."""
import numpy as np
import pandas as pd
from datetime import datetime
from config.config import Config
from config.logger import trading_logger
from src.technical_analysis import TechnicalAnalysis


class Backtester:
    def __init__(
        self,
        initial_balance: float = None,
        stop_loss_pct: float = None,
        take_profit_pct: float = None,
        position_size_pct: float = None,
        fee_rate: float = None,
    ):
        self.initial_balance = initial_balance or Config.INITIAL_BALANCE
        self.stop_loss_pct = stop_loss_pct or Config.STOP_LOSS_PERCENT
        self.take_profit_pct = take_profit_pct or Config.TAKE_PROFIT_PERCENT
        self.position_size_pct = position_size_pct or Config.POSITION_SIZE_PERCENT
        self.fee_rate = fee_rate or Config.FEE_RATE

    def run(self, eth_ohlcv: list, btc_ohlcv: list, timeframe: str = "1h") -> dict:
        """
        Run backtest on raw OHLCV data (list of [time, o, h, l, c, v]).
        Returns a results dict with trades, equity curve, and statistics.
        """
        ta = TechnicalAnalysis()

        def to_df(data):
            return pd.DataFrame(data, columns=["time", "open", "high", "low", "close", "volume"])

        eth_df = to_df(eth_ohlcv)
        btc_df = to_df(btc_ohlcv)

        eth_df = ta.generate_signals(eth_df, btc_df)
        if eth_df is None or len(eth_df) == 0:
            return {"error": "Not enough data to generate signals"}

        balance = self.initial_balance
        position = None
        trades = []
        equity_curve = [{"time": int(eth_df.iloc[0]["time"]), "balance": balance}]

        for i in range(len(eth_df)):
            row = eth_df.iloc[i]
            price = float(row["close"])
            high = float(row["high"])
            low = float(row["low"])
            signal = int(row["signal"])
            bar_time = int(row["time"])

            # Manage existing position
            if position is not None:
                # Check stop loss (using low of bar)
                if low <= position["stop_loss"]:
                    exit_price = position["stop_loss"]
                    pnl = (exit_price - position["entry_price"]) * position["size"]
                    exit_fee = exit_price * position["size"] * self.fee_rate
                    balance += pnl - exit_fee
                    trades.append({
                        "entry_time": position["entry_time"],
                        "exit_time": bar_time,
                        "entry_price": position["entry_price"],
                        "exit_price": exit_price,
                        "size": position["size"],
                        "pnl": round(pnl - exit_fee - position["entry_fee"], 2),
                        "pnl_pct": round(((exit_price - position["entry_price"]) / position["entry_price"]) * 100, 2),
                        "reason": "Stop Loss",
                    })
                    position = None
                    equity_curve.append({"time": bar_time, "balance": round(balance, 2)})
                    continue

                # Check take profit (using high of bar)
                if high >= position["take_profit"]:
                    exit_price = position["take_profit"]
                    pnl = (exit_price - position["entry_price"]) * position["size"]
                    exit_fee = exit_price * position["size"] * self.fee_rate
                    balance += pnl - exit_fee
                    trades.append({
                        "entry_time": position["entry_time"],
                        "exit_time": bar_time,
                        "entry_price": position["entry_price"],
                        "exit_price": exit_price,
                        "size": position["size"],
                        "pnl": round(pnl - exit_fee - position["entry_fee"], 2),
                        "pnl_pct": round(((exit_price - position["entry_price"]) / position["entry_price"]) * 100, 2),
                        "reason": "Take Profit",
                    })
                    position = None
                    equity_curve.append({"time": bar_time, "balance": round(balance, 2)})
                    continue

                # Trailing stop update
                if price > position["highest_price"]:
                    position["highest_price"] = price
                    new_sl = price * (1 - self.stop_loss_pct)
                    if new_sl > position["stop_loss"]:
                        position["stop_loss"] = new_sl

                # Sell signal
                if signal == -1:
                    pnl = (price - position["entry_price"]) * position["size"]
                    exit_fee = price * position["size"] * self.fee_rate
                    balance += pnl - exit_fee
                    trades.append({
                        "entry_time": position["entry_time"],
                        "exit_time": bar_time,
                        "entry_price": position["entry_price"],
                        "exit_price": price,
                        "size": position["size"],
                        "pnl": round(pnl - exit_fee - position["entry_fee"], 2),
                        "pnl_pct": round(((price - position["entry_price"]) / position["entry_price"]) * 100, 2),
                        "reason": "Sell Signal",
                    })
                    position = None
                    equity_curve.append({"time": bar_time, "balance": round(balance, 2)})
                    continue

            # Entry
            if signal == 1 and position is None:
                capital = balance * self.position_size_pct
                size = capital / price
                entry_fee = capital * self.fee_rate
                stop_loss = price * (1 - self.stop_loss_pct)
                take_profit = price * (1 + self.take_profit_pct)
                balance -= entry_fee
                position = {
                    "entry_price": price,
                    "entry_time": bar_time,
                    "size": size,
                    "stop_loss": stop_loss,
                    "take_profit": take_profit,
                    "highest_price": price,
                    "entry_fee": entry_fee,
                }

            # Record equity periodically (every 10 bars)
            if i % 10 == 0:
                mark_balance = balance
                if position:
                    mark_balance += (price - position["entry_price"]) * position["size"]
                equity_curve.append({"time": bar_time, "balance": round(mark_balance, 2)})

        # Close any remaining position at last price
        if position is not None:
            last_price = float(eth_df.iloc[-1]["close"])
            last_time = int(eth_df.iloc[-1]["time"])
            pnl = (last_price - position["entry_price"]) * position["size"]
            exit_fee = last_price * position["size"] * self.fee_rate
            balance += pnl - exit_fee
            trades.append({
                "entry_time": position["entry_time"],
                "exit_time": last_time,
                "entry_price": position["entry_price"],
                "exit_price": last_price,
                "size": position["size"],
                "pnl": round(pnl - exit_fee - position["entry_fee"], 2),
                "pnl_pct": round(((last_price - position["entry_price"]) / position["entry_price"]) * 100, 2),
                "reason": "End of Data",
            })
            equity_curve.append({"time": last_time, "balance": round(balance, 2)})

        # --- Compute statistics ---
        wins = [t for t in trades if t["pnl"] > 0]
        losses = [t for t in trades if t["pnl"] <= 0]
        total_pnl = sum(t["pnl"] for t in trades)
        gross_wins = sum(t["pnl"] for t in wins) if wins else 0
        gross_losses = abs(sum(t["pnl"] for t in losses)) if losses else 0

        # Max drawdown from equity curve
        balances = [e["balance"] for e in equity_curve]
        peak = balances[0]
        max_dd = 0
        for b in balances:
            if b > peak:
                peak = b
            dd = (peak - b) / peak * 100 if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd

        # Sharpe ratio (from trade returns)
        if len(trades) > 1:
            returns = [t["pnl_pct"] / 100 for t in trades]
            sharpe = (np.mean(returns) / np.std(returns)) * np.sqrt(len(trades)) if np.std(returns) > 0 else 0
        else:
            sharpe = 0

        # Average hold duration (in bars)
        if trades:
            durations = [(t["exit_time"] - t["entry_time"]) / (3600 * 1000) for t in trades]
            avg_duration_hours = round(np.mean(durations), 1)
        else:
            avg_duration_hours = 0

        stats = {
            "initial_balance": self.initial_balance,
            "final_balance": round(balance, 2),
            "total_return_pct": round((balance - self.initial_balance) / self.initial_balance * 100, 2),
            "total_pnl": round(total_pnl, 2),
            "total_trades": len(trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / len(trades) * 100, 2) if trades else 0,
            "profit_factor": round(gross_wins / gross_losses, 2) if gross_losses > 0 else 0,
            "avg_win": round(gross_wins / len(wins), 2) if wins else 0,
            "avg_loss": round(-gross_losses / len(losses), 2) if losses else 0,
            "max_drawdown_pct": round(max_dd, 2),
            "sharpe_ratio": round(sharpe, 2),
            "avg_duration_hours": avg_duration_hours,
            "best_trade": round(max(t["pnl"] for t in trades), 2) if trades else 0,
            "worst_trade": round(min(t["pnl"] for t in trades), 2) if trades else 0,
        }

        return {
            "stats": stats,
            "trades": trades,
            "equity_curve": equity_curve,
            "config": {
                "stop_loss_pct": self.stop_loss_pct * 100,
                "take_profit_pct": self.take_profit_pct * 100,
                "position_size_pct": self.position_size_pct * 100,
                "fee_rate": self.fee_rate * 100,
                "timeframe": timeframe,
            },
        }
