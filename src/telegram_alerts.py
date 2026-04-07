import requests
from datetime import datetime
from config.config import Config
from config.logger import alert_logger

class TelegramAlerts:
    def __init__(self):
        self.token = Config.TELEGRAM_BOT_TOKEN
        self.user_id = Config.TELEGRAM_USER_ID
        self.api_url = f"https://api.telegram.org/bot{self.token}/sendMessage"
    
    def send_message(self, message):
        if self.user_id == "YOUR_TELEGRAM_USER_ID":
            alert_logger.warning("Telegram User ID not configured")
            return False
        
        try:
            payload = {
                'chat_id': self.user_id,
                'text': message,
                'parse_mode': 'HTML'
            }
            response = requests.post(self.api_url, json=payload, timeout=5)
            
            if response.status_code == 200:
                alert_logger.info(f"Message sent successfully")
                return True
            else:
                alert_logger.error(f"Failed to send message: {response.status_code}")
                return False
        except Exception as e:
            alert_logger.error(f"Error sending telegram message: {e}")
            return False
    
    def notify_buy(self, price, size, capital, stop_loss, take_profit, timeframe=None):
        tf_label = f" ({timeframe})" if timeframe else ""
        message = f"""<b>🟢 BUY ORDER EXECUTED{tf_label}</b>
        
Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Symbol: ETH/USDT
Entry Price: ${price:.2f}
Size: {size:.4f} ETH
Capital: ${capital:.2f}
Stop Loss: ${stop_loss:.2f}
Take Profit: ${take_profit:.2f}"""
        
        self.send_message(message)
    
    def notify_sell(self, entry_price, exit_price, pnl, pnl_percent, reason):
        emoji = "🟢" if pnl >= 0 else "🔴"
        result = "WIN" if pnl >= 0 else "LOSS"
        message = f"""<b>{emoji} POSITION CLOSED — {result}</b>

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Reason: {reason}
Symbol: ETH/USDT
Entry Price: ${entry_price:.2f}
Exit Price: ${exit_price:.2f}
PnL: ${pnl:.2f} ({pnl_percent:+.2f}%)"""
        
        self.send_message(message)
    
    def notify_error(self, error_message):
        message = f"""<b>⚠️ BOT ERROR</b>

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Error: {error_message}"""
        
        self.send_message(message)
    
    def notify_daily_summary(self, daily_pnl, total_trades, win_rate, balance):
        emoji = "🟢" if daily_pnl >= 0 else "🔴"
        message = f"""<b>📊 DAILY SUMMARY</b>

Date: {datetime.now().strftime('%Y-%m-%d')}
Daily PnL: {emoji} ${daily_pnl:+.2f}
Total Trades: {total_trades}
Win Rate: {win_rate:.1f}%
Balance: ${balance:.2f}"""
        
        self.send_message(message)
    
    def notify_daily_loss_limit_reached(self, daily_loss):
        message = f"""<b>🛑 DAILY LOSS LIMIT REACHED</b>

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Daily Loss: ${daily_loss:.2f}
Trading paused until midnight."""
        
        self.send_message(message)
    
    def notify_bot_start(self):
        message = f"""<b>🤖 BOT STARTED</b>

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Symbol: ETH/USDT
Mode: Multi-Timeframe Scanner
Timeframes: 1m, 3m, 5m, 15m, 30m, 1h, 4h"""
        
        self.send_message(message)
    
    def notify_bot_stop(self, reason):
        message = f"""<b>🛑 BOT STOPPED</b>

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Reason: {reason}"""
        
        self.send_message(message)

alerts = TelegramAlerts()
