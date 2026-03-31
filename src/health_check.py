import time
import subprocess
from datetime import datetime
from config.logger import trading_logger
from config.config import Config

class HealthCheck:
    def __init__(self):
        self.last_check = datetime.now()
        self.check_interval = 300
        self.max_retries = 3
        self.retry_count = 0
    
    def check_api_connectivity(self):
        try:
            import requests
            # Use testnet or mainnet URL based on configuration
            if Config.TESTNET:
                base_url = 'https://testnet.binance.vision'
            elif Config.DEMO_MODE:
                base_url = 'https://demo-api.binance.com'
            else:
                base_url = 'https://api.binance.com'
            response = requests.get(f'{base_url}/api/v3/ticker/price?symbol=ETHUSDT', timeout=5)

            if response.status_code == 200:
                self.retry_count = 0
                return True
            return False
        except Exception as e:
            trading_logger.error(f"API connectivity check failed: {e}")
            return False
    
    def check_database_connection(self):
        try:
            from src.database import db
            conn = db.get_connection()
            conn.execute('SELECT 1')
            conn.close()
            return True
        except Exception as e:
            trading_logger.error(f"Database connectivity check failed: {e}")
            return False
    
    def run_health_check(self):
        api_ok = self.check_api_connectivity()
        db_ok = self.check_database_connection()
        
        if not api_ok or not db_ok:
            self.retry_count += 1
            trading_logger.warning(f"Health check failed. Retry count: {self.retry_count}/{self.max_retries}")
            
            if self.retry_count >= self.max_retries:
                trading_logger.critical("Max retries reached. System requires restart")
                return False
        else:
            self.retry_count = 0
        
        return True
    
    def auto_reconnect(self):
        if not self.run_health_check():
            trading_logger.info("Attempting auto-reconnect...")
            time.sleep(5)
            return False
        
        return True

health_check = HealthCheck()
