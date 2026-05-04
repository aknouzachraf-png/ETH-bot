import time
from datetime import datetime, timedelta
from config.config import Config
from config.logger import trading_logger
from src.binance_api import binance_api
from src.database import db
from src.telegram_alerts import alerts
from src.risk_manager import risk_manager
from src.technical_analysis import ta
from src.metrics import metrics
from src.order_flow import order_flow
from src.mtf_scanner import mtf_scanner, TF_RISK

class TradingEngine:
    def __init__(self):
        self.symbol = Config.TRADING_SYMBOL
        self.btc_symbol = 'BTCUSDT'
        self.timeframe = Config.TIMEFRAME
        self.position = None
        self.trades_history = []
        self.equity_history = [Config.INITIAL_BALANCE]
        self.last_signal = 0
        self.consecutive_failed_signals = 0
        self.last_bar_time = None
        self.trading_enabled = True
        self.daily_reset_done = False
        self.current_vol_data = {}
        self.trade_cooldown_until = None  # cooldown after closing a trade
        self.active_timeframe = None  # TF of the currently active trade
        self.last_scan_summary = {}  # latest MTF scan result for API
        self.daily_loss_alert_sent = False  # prevent spam: only alert once per day
        self.buy_error_alert_sent = False  # prevent spam: only alert buy error once until resolved
        
        # Recover open position from DB on startup
        self._recover_position()
        self._recover_balance()
        self._recover_exchange_position()
        
        trading_logger.info("Trading Engine initialized")
    
    def _recover_position(self):
        """Recover an open position from the database after restart."""
        try:
            conn = db.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM trades WHERE status='open' ORDER BY id DESC LIMIT 1"
            )
            row = cursor.fetchone()
            conn.close()
            
            if row:
                trade = dict(row)
                entry_time = datetime.fromisoformat(trade['timestamp'])
                self.position = {
                    'entry_price': trade['entry_price'],
                    'entry_time': entry_time,
                    'size': trade['size'],
                    'capital': trade['capital'],
                    'stop_loss': trade['stop_loss'],
                    'take_profit': trade['take_profit'],
                    'highest_price': trade['entry_price'],
                    'entry_fee': trade['entry_fee'],
                    'status': 'open'
                }
                trading_logger.info(
                    f"RECOVERED open position from DB: entry=${trade['entry_price']:.2f} "
                    f"size={trade['size']:.4f} SL=${trade['stop_loss']:.2f} TP=${trade['take_profit']:.2f}"
                )
            else:
                trading_logger.info("No open position to recover")
        except Exception as e:
            trading_logger.warning(f"Position recovery failed: {e}")
    
    def _recover_exchange_position(self):
        """If DB has no open position but exchange holds ETH, create a position from exchange state."""
        if self.position is not None:
            return  # already have a position from DB
        try:
            balance = binance_api.get_full_balance()
            if balance is None:
                return
            eth_held = balance.get('ETH', {}).get('free', 0)
            if eth_held < 0.001:
                return  # no meaningful ETH
            current_price = binance_api.get_current_price(self.symbol)
            if current_price is None:
                return
            capital = eth_held * current_price
            stop_loss = risk_manager.calculate_stop_loss(current_price)
            take_profit = risk_manager.calculate_take_profit(current_price)
            self.position = {
                'entry_price': current_price,
                'entry_time': datetime.now(),
                'size': eth_held,
                'capital': capital,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'highest_price': current_price,
                'entry_fee': 0,
                'status': 'open'
            }
            # Insert into DB so it's tracked
            trade_record = {
                'timestamp': datetime.now().isoformat(),
                'type': 'BUY',
                'entry_price': current_price,
                'size': eth_held,
                'capital': capital,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'entry_fee': 0,
                'status': 'open'
            }
            self.trades_history.append(trade_record)
            db.log_trade(trade_record)
            trading_logger.warning(
                f"EXCHANGE RECOVERY: Found {eth_held:.4f} ETH (${capital:.2f}) on exchange with no DB position. "
                f"Created synthetic open position at ${current_price:.2f}"
            )
            alerts.notify_error(
                f"Recovered orphan position: {eth_held:.4f} ETH (${capital:.2f}) found on exchange"
            )
        except Exception as e:
            trading_logger.warning(f"Exchange position recovery failed: {e}")

    def _recover_balance(self):
        """Recover the last known balance from bot_status table."""
        try:
            conn = db.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT balance FROM bot_status ORDER BY id DESC LIMIT 1"
            )
            row = cursor.fetchone()
            conn.close()
            
            if row:
                saved_balance = row['balance']
                risk_manager.update_balance(saved_balance)
                risk_manager.daily_start_balance = saved_balance
                trading_logger.info(f"RECOVERED balance from DB: ${saved_balance:.2f}")
            else:
                trading_logger.info(f"No saved balance — using initial: ${Config.INITIAL_BALANCE:.2f}")
        except Exception as e:
            trading_logger.warning(f"Balance recovery failed: {e}")
    
    def fetch_data(self):
        trading_logger.debug("Fetching market data...")
        
        eth_df = binance_api.get_klines(self.symbol, self.timeframe, limit=200)
        btc_df = binance_api.get_klines(self.btc_symbol, self.timeframe, limit=200)
        
        if eth_df is None or btc_df is None:
            trading_logger.error("Failed to fetch market data")
            return None, None
        
        return eth_df, btc_df
    
    def check_daily_reset(self):
        current_hour = datetime.now().hour
        
        if current_hour == 0 and not self.daily_reset_done:
            risk_manager.reset_daily_metrics()
            self.daily_reset_done = True
            self.daily_loss_alert_sent = False  # reset alert flag for new day
            trading_logger.info("Daily metrics reset at midnight")
            alerts.notify_daily_summary(
                risk_manager.get_daily_loss(),
                len([t for t in self.trades_history if t['status'] == 'closed']),
                metrics.win_rate([t for t in self.trades_history if 'pnl' in t]),
                risk_manager.current_balance
            )
        elif current_hour != 0:
            self.daily_reset_done = False
    
    def check_risk_limits(self):
        daily_loss = risk_manager.get_daily_loss()
        
        # Only check if there is actual LOSS (positive daily_loss means balance dropped)
        if daily_loss <= 0:
            # Balance is same or higher — no loss, trading is fine
            self.trading_enabled = True
            return True
        
        # Compare in same units: both as ratios (0.06 = 6%)
        daily_loss_ratio = daily_loss / risk_manager.daily_start_balance if risk_manager.daily_start_balance > 0 else 0
        
        if daily_loss_ratio >= Config.DAILY_LOSS_LIMIT_PERCENT:
            self.trading_enabled = False
            daily_loss_pct = daily_loss_ratio * 100
            trading_logger.warning(f"Daily loss limit reached: {daily_loss_pct:.2f}% (limit: {Config.DAILY_LOSS_LIMIT_PERCENT * 100:.1f}%)")
            # Only send Telegram alert ONCE per day
            if not self.daily_loss_alert_sent:
                alerts.notify_daily_loss_limit_reached(daily_loss)
                self.daily_loss_alert_sent = True
            return False
        
        self.trading_enabled = True
        return True
    
    def generate_signal(self, eth_df, btc_df):
        if eth_df is None or btc_df is None:
            return 0
        
        eth_df = ta.generate_signals(eth_df, btc_df)
        
        if eth_df is None:
            return 0
        
        current_signal = ta.get_current_signal(eth_df)
        return current_signal
    
    def enter_trade(self, price, opportunity=None):
        if self.position is not None:
            trading_logger.warning("Position already open, skipping entry")
            return False
        
        if not self.trading_enabled:
            trading_logger.warning("Trading disabled due to daily loss limit")
            return False
        
        try:
            capital, size = risk_manager.calculate_position_size(price)
            
            # Adaptive position sizing based on volatility regime
            vol_regime = self.current_vol_data.get("regime", "NORMAL")
            vol_scale = 1.0
            if vol_regime == "HIGH":
                vol_scale = 0.6   # reduce 40% in high vol
            elif vol_regime == "EXTREME":
                vol_scale = 0.3   # reduce 70% in extreme vol
            elif vol_regime == "LOW":
                vol_scale = 0.8   # slightly reduce in low vol (choppy, many fakeouts)
            # NORMAL = 1.0 full size
            
            if vol_scale != 1.0:
                capital *= vol_scale
                size = capital / price
                trading_logger.info(f"Vol-adjusted position: {vol_scale:.0%} of normal ({vol_regime})")
            
            entry_fee = risk_manager.apply_entry_fee(capital)

            # Dynamic SL/TP from opportunity, else fallback to config
            if opportunity and opportunity.sl and opportunity.tp:
                stop_loss = opportunity.sl
                take_profit = opportunity.tp
                self.active_timeframe = opportunity.timeframe
                trading_logger.info(
                    f"Dynamic SL/TP from {opportunity.timeframe}: "
                    f"SL=${stop_loss:.2f} ({opportunity.sl_pct:.1f}%) "
                    f"TP=${take_profit:.2f} ({opportunity.tp_pct:.1f}%)"
                )
            else:
                stop_loss = risk_manager.calculate_stop_loss(price)
                take_profit = risk_manager.calculate_take_profit(price)
                self.active_timeframe = Config.TIMEFRAME
            
            # Place REAL market buy order on Binance
            order_id = binance_api.place_order(self.symbol, "buy", size, order_type="market")
            if order_id is None:
                trading_logger.error("Exchange BUY order failed — not entering trade")
                if not self.buy_error_alert_sent:
                    alerts.notify_error("Exchange BUY order failed — check balance")
                    self.buy_error_alert_sent = True
                return False
            
            # Reset buy error flag on success
            self.buy_error_alert_sent = False
            trading_logger.info(f"Exchange BUY order placed — ID: {order_id}")
            
            self.position = {
                'entry_price': price,
                'entry_time': datetime.now(),
                'size': size,
                'capital': capital,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'highest_price': price,
                'entry_fee': entry_fee,
                'order_id': order_id,
                'status': 'open'
            }
            
            new_balance = risk_manager.current_balance - entry_fee
            risk_manager.update_balance(new_balance)
            
            trade_record = {
                'timestamp': datetime.now().isoformat(),
                'type': 'BUY',
                'entry_price': price,
                'size': size,
                'capital': capital,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'entry_fee': entry_fee,
                'status': 'open'
            }
            
            self.trades_history.append(trade_record)
            db.log_trade(trade_record)
            
            alerts.notify_buy(price, size, capital, stop_loss, take_profit, timeframe=self.active_timeframe)
            trading_logger.info(f"BUY: ${price:.2f} | Size: {size:.4f} | SL: ${stop_loss:.2f} | TP: ${take_profit:.2f}")
            
            return True
        
        except Exception as e:
            trading_logger.error(f"Error entering trade: {e}")
            alerts.notify_error(f"Entry error: {str(e)}")
            return False
    
    def exit_trade(self, price, reason):
        if self.position is None:
            return False

        if hasattr(self, "exit_in_progress") and self.exit_in_progress:
            trading_logger.warning("Exit already in progress — skipping duplicate SELL")
            return False

        self.exit_in_progress = True

        try:
            entry_price = self.position['entry_price']
            size = self.position['size']

            # STEP 1: SYNC WITH EXCHANGE (CRITICAL FIX)
            balance = binance_api.get_full_balance()
            current_price = binance_api.get_current_price(self.symbol)

            if balance and current_price:
                actual_eth = balance.get('ETH', {}).get('free', 0)
                position_value = actual_eth * current_price

                MIN_ETH = 0.0001
                MIN_USD = 10

                # If position is basically gone → force close internally
                if actual_eth < MIN_ETH or position_value < MIN_USD:
                    trading_logger.warning(
                        f"Position already CLOSED on exchange (dust): {actual_eth:.6f} ETH ≈ ${position_value:.2f}"
                    )

                    self.position = None
                    self.active_timeframe = None
                    return True
            
            exit_value = price * size
            exit_fee = risk_manager.apply_exit_fee(exit_value)
            
            pnl = (price - entry_price) * size
            pnl_percent = ((price - entry_price) / entry_price) * 100
            
            duration = (datetime.now() - self.position['entry_time']).total_seconds() / 3600
            
            balance_after_pnl = risk_manager.current_balance + pnl
            new_balance = balance_after_pnl - exit_fee
            risk_manager.update_balance(new_balance)
            
            # Update trade in DB via UPDATE (not duplicate INSERT)
            conn = db.get_connection()
            cursor = conn.cursor()
            try:
                cursor.execute(
                    """UPDATE trades SET exit_price=?, pnl=?, pnl_percent=?, exit_fee=?,
                       duration_hours=?, status='closed'
                       WHERE entry_price=? AND status='open'
                       ORDER BY id DESC LIMIT 1""",
                    (price, pnl, pnl_percent, exit_fee, duration, entry_price)
                )
                conn.commit()
            finally:
                conn.close()
                            balance = binance_api.get_full_balance()
                            current_price = binance_api.get_current_price(self.symbol)
            for trade in self.trades_history:
                if (trade['type'] == 'BUY' and trade['entry_price'] == entry_price and 
                    trade['status'] == 'open'):
                    trade['status'] = 'closed'
                    trade['exit_price'] = price
                    trade['pnl'] = pnl
                    trade['pnl_percent'] = pnl_percent
                    trade['exit_fee'] = exit_fee
            
            alerts.notify_sell(entry_price, price, pnl, pnl_percent, reason)
            trading_logger.info(f"SELL: ${price:.2f} | PnL: ${pnl:.2f} ({pnl_percent:.2f}%) | Reason: {reason}")
            self.sell_error_sent = False
            
            self.equity_history.append(new_balance)
            
            self.position = None
            self.active_timeframe = None
            # Cooldown: wait 2 minutes after closing before next entry
                            order_id = binance_api.place_order(self.symbol, "sell", size, order_type="market")

                            if order_id is None:
                                trading_logger.error("SELL failed — checking if already closed")

                                balance = binance_api.get_full_balance()
                                current_price = binance_api.get_current_price(self.symbol)

                                if balance and current_price:
                                    actual_eth = balance.get('ETH', {}).get('free', 0)
                                    position_value = actual_eth * current_price

                                    MIN_ETH = 0.0001
                                    MIN_USD = 10

                                    if actual_eth < MIN_ETH or position_value < MIN_USD:
                                        trading_logger.warning("Detected position already closed after SELL failure")

                                        self.position = None
                                        self.active_timeframe = None
                                        return True

                                # prevent spam (send only once)
                                if not hasattr(self, "sell_error_sent"):
                                    self.sell_error_sent = False

                                if not self.sell_error_sent:
                                    alerts.notify_error("SELL order failed on exchange — will retry")
                                    self.sell_error_sent = True

                                return False
            return True
        
        except Exception as e:
            trading_logger.error(f"Error exiting trade: {e}")
            alerts.notify_error(f"Exit error: {str(e)}")
            return False
    
    def manage_position(self, price):
        if self.position is None:
            return
        
        # Trailing stop based on the active timeframe's SL %
        tf_sl_pct = Config.STOP_LOSS_PERCENT
        if self.active_timeframe and self.active_timeframe in TF_RISK:
            tf_sl_pct = TF_RISK[self.active_timeframe]["sl"]

        if price > self.position['highest_price']:
            self.position['highest_price'] = price
            new_sl = price * (1 - tf_sl_pct)
            
            if new_sl > self.position['stop_loss']:
                self.position['stop_loss'] = new_sl
        
        if price <= self.position['stop_loss']:
            self.exit_trade(price, "Stop Loss Hit")
        
        elif price >= self.position['take_profit']:
            self.exit_trade(price, "Take Profit Hit")
    
    def run_trading_cycle(self):
        try:
            self.check_daily_reset()
            self.check_risk_limits()

            # STEP 1: Order flow analysis FIRST — check if real trading is happening
            try:
                order_flow.fetch_from_exchange(binance_api.public_exchange)
                flow_analysis = order_flow.analyze()
                if flow_analysis.get("ready"):
                    trading_logger.debug(
                        f"Order flow: score={flow_analysis.get('flow_score', 0)}/5 "
                        f"direction={flow_analysis.get('flow_direction', 'N/A')} "
                        f"real={flow_analysis.get('real_trade_ratio', 0):.1f}% "
                        f"delta={flow_analysis.get('volume_delta_pct', 0):.1f}%"
                    )
            except Exception as e:
                trading_logger.warning(f"Order flow fetch failed: {e}")

            # STEP 2: Fetch market data (1h) for volatility check
            eth_df, btc_df = self.fetch_data()
            
            if eth_df is None or btc_df is None:
                self.consecutive_failed_signals += 1
                if self.consecutive_failed_signals > 3:
                    alerts.notify_error(f"Failed to fetch data {self.consecutive_failed_signals} times")
                return
            
            self.consecutive_failed_signals = 0
            
            current_price = float(eth_df.iloc[-1]['close'])

            # STEP 2.5: Volatility analysis
            vol_data = ta.compute_volatility(eth_df)
            vol_regime = vol_data.get("regime", "UNKNOWN")
            if vol_data.get("ready"):
                trading_logger.debug(
                    f"Volatility: regime={vol_regime} "
                    f"recent={vol_data.get('vol_recent', 0):.3f}% "
                    f"ratio={vol_data.get('vol_ratio', 0):.2f}x "
                    f"ATR%={vol_data.get('atr_pct', 0):.3f}% "
                    f"pctile={vol_data.get('vol_percentile', 0):.0f}th"
                )
            self.current_vol_data = vol_data


            # STEP 5: Manage existing position (SL/TP)
            if self.position is not None:
                # 🔥 GLOBAL SYNC FIX (runs every cycle)
                balance = binance_api.get_full_balance()
                current_price = binance_api.get_current_price(self.symbol)

                if balance and current_price:
                    actual_eth = balance.get('ETH', {}).get('free', 0)
                    position_value = actual_eth * current_price

                    MIN_ETH = 0.0001
                    MIN_USD = 10

                    if actual_eth < MIN_ETH or position_value < MIN_USD:
                        trading_logger.warning("Position desynced — auto-fixing (no ETH on exchange)")
                        self.position = None
                        self.active_timeframe = None

                self.manage_position(current_price)

                # Also check sell signal from 1h for early exit
                signal = self.generate_signal(eth_df, btc_df)
                if signal == -1:
                    self.exit_trade(current_price, "Sell Signal")
                
                # If still in position, skip scanning for new entries
                if self.position is not None:
                    db.log_bot_status(
                        risk_manager.current_balance,
                        1,
                        risk_manager.get_daily_loss()
                    )
                    return

            # ── No position: run multi-timeframe scanner ──

            # Cooldown check
            if self.trade_cooldown_until and datetime.now() < self.trade_cooldown_until:
                remaining = (self.trade_cooldown_until - datetime.now()).total_seconds()
                trading_logger.debug(f"Trade cooldown active — {remaining:.0f}s remaining")
                db.log_bot_status(
                    risk_manager.current_balance,
                    0,
                    risk_manager.get_daily_loss()
                )
                return

            if not self.trading_enabled:
                db.log_bot_status(
                    risk_manager.current_balance,
                    0,
                    risk_manager.get_daily_loss()
                )
                return

            # STEP 3: Multi-timeframe scan
            best = mtf_scanner.run_full_scan()
            self.last_scan_summary = mtf_scanner.get_scan_summary()

            if best is None:
                trading_logger.info("MTF: No opportunity — skipping entry")
                db.log_bot_status(
                    risk_manager.current_balance,
                    0,
                    risk_manager.get_daily_loss()
                )
                return

            # STEP 4: Final gates — volatility + order flow
            if vol_regime == "EXTREME":
                trading_logger.info(
                    f"ENTRY BLOCKED — Volatility too extreme ({vol_data.get('vol_percentile', 0):.0f}th pctile)"
                )
            else:
                can_trade, reason = order_flow.should_trade()
                if can_trade:
                    flow_dir = order_flow.get_flow_direction()
                    if best.signal == "BUY" and flow_dir == "BEARISH":
                        trading_logger.info("ENTRY BLOCKED — Order flow direction is BEARISH")
                    elif best.signal == "SELL" and flow_dir == "BULLISH":
                        trading_logger.info("ENTRY BLOCKED — Order flow direction is BULLISH")
                    else:
                        trading_logger.info(
                            f"ENTRY APPROVED — MTF: {best.timeframe} {best.signal} "
                            f"rank={best.rank_score:.1f} | Order flow: {reason} | Vol: {vol_regime}"
                        )
                        if best.signal == "BUY":
                            self.enter_trade(current_price, opportunity=best)
                        # SELL signal without open position → skip (spot-only, no shorting)
                else:
                    trading_logger.info(f"ENTRY BLOCKED — {reason}")
            
            db.log_bot_status(
                risk_manager.current_balance,
                1 if self.position else 0,
                risk_manager.get_daily_loss()
            )
        
        except Exception as e:
            trading_logger.error(f"Error in trading cycle: {e}")
            alerts.notify_error(f"Trading cycle error: {str(e)}")
    
    def run(self):
        alerts.notify_bot_start()
        trading_logger.info("Trading engine started")
        
        try:
            while True:
                self.run_trading_cycle()
                time.sleep(60)
        
        except KeyboardInterrupt:
            alerts.notify_bot_stop("Manual stop")
            trading_logger.info("Bot stopped manually")
        
        except Exception as e:
            alerts.notify_bot_stop(f"Error: {str(e)}")
            trading_logger.error(f"Critical error: {e}")

engine = TradingEngine()
