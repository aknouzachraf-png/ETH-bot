import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

class Config:
    BASE_DIR = Path(__file__).parent.parent
    
    BINANCE_API_KEY = os.getenv('BINANCE_API_KEY')
    BINANCE_API_SECRET = os.getenv('BINANCE_API_SECRET')
    
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    TELEGRAM_USER_ID = os.getenv('TELEGRAM_USER_ID')
    
    TRADING_SYMBOL = os.getenv('TRADING_SYMBOL', 'ETHUSDT')
    INITIAL_BALANCE = float(os.getenv('INITIAL_BALANCE', 10000))
    POSITION_SIZE_PERCENT = float(os.getenv('POSITION_SIZE_PERCENT', 0.5))
    STOP_LOSS_PERCENT = float(os.getenv('STOP_LOSS_PERCENT', 0.01))
    TAKE_PROFIT_PERCENT = float(os.getenv('TAKE_PROFIT_PERCENT', 0.02))
    DAILY_LOSS_LIMIT_PERCENT = float(os.getenv('DAILY_LOSS_LIMIT_PERCENT', 0.06))
    
    TIMEFRAME = os.getenv('TIMEFRAME', '5m')
    DATABASE_PATH = BASE_DIR / os.getenv('DATABASE_PATH', 'data/trading_bot.db')
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    
    TESTNET = os.getenv('BINANCE_TESTNET', 'False').lower() in ('1','true','yes')
    DEMO_MODE = os.getenv('BINANCE_DEMO_MODE', 'False').lower() in ('1','true','yes')
    MA_SHORT = 20
    MA_LONG = 50
    BTC_SYMBOL = 'BTCUSDT'
    FEE_RATE = 0.001
    
    @staticmethod
    def validate():
        if not Config.BINANCE_API_KEY or not Config.BINANCE_API_SECRET:
            raise ValueError("Binance API credentials not configured")
        if not Config.TELEGRAM_BOT_TOKEN or Config.TELEGRAM_USER_ID == "YOUR_TELEGRAM_USER_ID":
            print("WARNING: Telegram alerts not configured properly")
        return True

if __name__ == "__main__":
    Config.validate()
    print("Configuration loaded successfully")
