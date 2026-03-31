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
        
        trading_logger.info("Trading Engine initialized")
    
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
        daily_loss_pct = risk_manager.get_daily_loss_percent()
        
        if daily_loss_pct >= Config.DAILY_LOSS_LIMIT_PERCENT:
            self.trading_enabled = False
            trading_logger.warning(f"Daily loss limit reached: {daily_loss_pct:.2f}%")
            alerts.notify_daily_loss_limit_reached(daily_loss)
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
    
    def enter_trade(self, price):
        if self.position is not None:
            trading_logger.warning("Position already open, skipping entry")
            return False
        
        if not self.trading_enabled:
            trading_logger.warning("Trading disabled due to daily loss limit")
            return False
        
        try:
            capital, size = risk_manager.calculate_position_size(price)
            entry_fee = risk_manager.apply_entry_fee(capital)
            stop_loss = risk_manager.calculate_stop_loss(price)
            take_profit = risk_manager.calculate_take_profit(price)
            
            self.position = {
                'entry_price': price,
                'entry_time': datetime.now(),
                'size': size,
                'capital': capital,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'highest_price': price,
                'entry_fee': entry_fee,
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
            
            alerts.notify_buy(price, size, capital, stop_loss, take_profit)
            trading_logger.info(f"BUY: ${price:.2f} | Size: {size:.4f} | SL: ${stop_loss:.2f} | TP: ${take_profit:.2f}")
            
            return True
        
        except Exception as e:
            trading_logger.error(f"Error entering trade: {e}")
            alerts.notify_error(f"Entry error: {str(e)}")
            return False
    
    def exit_trade(self, price, reason):
        if self.position is None:
            return False
        
        try:
            entry_price = self.position['entry_price']
            size = self.position['size']
            
            exit_value = price * size
            exit_fee = risk_manager.apply_exit_fee(exit_value)
            
            pnl = (price - entry_price) * size
            pnl_percent = ((price - entry_price) / entry_price) * 100
            
            duration = (datetime.now() - self.position['entry_time']).total_seconds() / 3600
            
            balance_after_pnl = risk_manager.current_balance + pnl
            new_balance = balance_after_pnl - exit_fee
            risk_manager.update_balance(new_balance)
            
            for trade in self.trades_history:
                if (trade['type'] == 'BUY' and trade['entry_price'] == entry_price and 
                    trade['status'] == 'open'):
                    trade['status'] = 'closed'
                    trade['exit_price'] = price
                    trade['pnl'] = pnl
                    trade['pnl_percent'] = pnl_percent
                    trade['exit_fee'] = exit_fee
                    
                    db.log_trade(trade)
            
            alerts.notify_sell(entry_price, price, pnl, pnl_percent, reason)
            trading_logger.info(f"SELL: ${price:.2f} | PnL: ${pnl:.2f} ({pnl_percent:.2f}%) | Reason: {reason}")
            
            self.equity_history.append(new_balance)
            
            self.position = None
            return True
        
        except Exception as e:
            trading_logger.error(f"Error exiting trade: {e}")
            alerts.notify_error(f"Exit error: {str(e)}")
            return False
    
    def manage_position(self, price):
        if self.position is None:
            return
        
        if price > self.position['highest_price']:
            self.position['highest_price'] = price
            new_sl = price * (1 - Config.STOP_LOSS_PERCENT)
            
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
            
            eth_df, btc_df = self.fetch_data()
            
            if eth_df is None or btc_df is None:
                self.consecutive_failed_signals += 1
                if self.consecutive_failed_signals > 3:
                    alerts.notify_error(f"Failed to fetch data {self.consecutive_failed_signals} times")
                return
            
            self.consecutive_failed_signals = 0
            
            current_price = float(eth_df.iloc[-1]['close'])
            signal = self.generate_signal(eth_df, btc_df)
            
            if signal == 0 and self.position is None:
                pass
            
            if signal == 1 and self.position is None and self.trading_enabled:
                self.enter_trade(current_price)
            
            if self.position is not None:
                self.manage_position(current_price)
            
            if signal == -1 and self.position is not None:
                self.exit_trade(current_price, "Sell Signal")
            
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
