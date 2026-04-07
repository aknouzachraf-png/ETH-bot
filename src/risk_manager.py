from datetime import datetime
from config.config import Config
from config.logger import trading_logger

class RiskManager:
    def __init__(self):
        self.initial_balance = Config.INITIAL_BALANCE
        self.daily_loss_limit_percent = Config.DAILY_LOSS_LIMIT_PERCENT
        self.stop_loss_percent = Config.STOP_LOSS_PERCENT
        self.take_profit_percent = Config.TAKE_PROFIT_PERCENT
        self.position_size_percent = Config.POSITION_SIZE_PERCENT
        self.max_daily_loss = self.initial_balance * self.daily_loss_limit_percent
        self.current_balance = self.initial_balance
        self.daily_loss = 0
        self.daily_start_balance = self.initial_balance
    
    def reset_daily_metrics(self):
        self.daily_loss = 0
        self.daily_start_balance = self.current_balance
        trading_logger.info(f"Daily metrics reset. Starting balance: ${self.current_balance:.2f}")
    
    def update_balance(self, new_balance):
        self.current_balance = new_balance
    
    def can_trade(self):
        daily_loss_pct = abs((self.current_balance - self.daily_start_balance) / self.daily_start_balance)
        
        if daily_loss_pct >= self.daily_loss_limit_percent:
            trading_logger.warning(f"Daily loss limit reached: {daily_loss_pct*100:.2f}%")
            return False
        
        return True
    
    def get_daily_loss(self):
        return self.daily_start_balance - self.current_balance
    
    def get_daily_loss_percent(self):
        if self.daily_start_balance == 0:
            return 0
        return abs((self.current_balance - self.daily_start_balance) / self.daily_start_balance) * 100
    
    def calculate_position_size(self, entry_price):
        capital = self.current_balance * self.position_size_percent
        size = capital / entry_price
        trading_logger.debug(f"Position size calculated: {size:.4f} ETH (Capital: ${capital:.2f})")
        return capital, size
    
    def calculate_stop_loss(self, entry_price, sl_pct=None):
        pct = sl_pct if sl_pct is not None else self.stop_loss_percent
        stop_loss = entry_price * (1 - pct)
        return stop_loss
    
    def calculate_take_profit(self, entry_price, tp_pct=None):
        pct = tp_pct if tp_pct is not None else self.take_profit_percent
        take_profit = entry_price * (1 + pct)
        return take_profit
    
    def calculate_pnl(self, entry_price, exit_price, size):
        pnl = (exit_price - entry_price) * size
        pnl_percent = ((exit_price - entry_price) / entry_price) * 100
        return pnl, pnl_percent
    
    def apply_exit_fee(self, exit_value):
        fee = exit_value * Config.FEE_RATE
        return fee
    
    def apply_entry_fee(self, capital):
        fee = capital * Config.FEE_RATE
        return fee
    
    def is_within_daily_loss_limit(self, potential_loss):
        remaining_loss_limit = self.max_daily_loss - abs(self.get_daily_loss())
        return potential_loss <= remaining_loss_limit
    
    def get_risk_metrics(self):
        return {
            'current_balance': self.current_balance,
            'daily_loss': self.get_daily_loss(),
            'daily_loss_percent': self.get_daily_loss_percent(),
            'max_daily_loss_limit': self.max_daily_loss,
            'remaining_daily_loss_limit': self.max_daily_loss - abs(self.get_daily_loss()),
            'can_trade': self.can_trade()
        }

risk_manager = RiskManager()
