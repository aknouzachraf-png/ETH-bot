import ccxt
import pandas as pd
from datetime import datetime, timedelta
import time
from config.config import Config
from config.logger import api_logger

class BinanceAPI:
    def __init__(self):
        self.api_key = Config.BINANCE_API_KEY
        self.api_secret = Config.BINANCE_API_SECRET

        if Config.TESTNET:
            self.exchange = ccxt.binance({
                'apiKey': self.api_key,
                'secret': self.api_secret,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'spot'
                },
                'timeout': 30000,
                'adjustForTimeDifference': True,
                'rateLimit': 1200,
                'testnet': True  # Binance uses this parameter for testnet
            })
            api_logger.info("Binance API client initialized in TESTNET mode")
        elif Config.DEMO_MODE:
            self.exchange = ccxt.binance({
                'apiKey': self.api_key,
                'secret': self.api_secret,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'spot',
                    'enableDemoTrading': True
                },
                'timeout': 30000,
                'adjustForTimeDifference': True,
                'rateLimit': 1200
            })
            self.exchange.enable_demo_trading(True)
            api_logger.info("Binance API client initialized in DEMO mode")
            # Public exchange for market data (demo API doesn't serve klines/ticker)
            self.public_exchange = ccxt.binance({
                'enableRateLimit': True,
                'options': {'defaultType': 'spot'},
                'timeout': 30000,
            })
        else:
            self.exchange = ccxt.binance({
                'apiKey': self.api_key,
                'secret': self.api_secret,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'spot'
                },
                'timeout': 30000,
                'adjustForTimeDifference': True,
                'rateLimit': 1200
            })
            api_logger.info("Binance API client initialized in LIVE mode")

        # Fallback: if no public_exchange was created, use the main one
        if not hasattr(self, 'public_exchange'):
            self.public_exchange = self.exchange

        self.calibrate_time()
        api_logger.info("Binance API client initialized")
    
    def calibrate_time(self):
        try:
            import requests
            # Use testnet or demo URL based on configuration
            if Config.TESTNET:
                base_url = 'https://testnet.binance.vision'
            else:
                base_url = 'https://demo-api.binance.com'
            response = requests.get(f'{base_url}/api/v3/time', timeout=5)
            if response.status_code == 200:
                data = response.json()
                server_time_sec = int(data['serverTime']) / 1000
                local_time_sec = int(time.time())
                time_diff = int((server_time_sec - local_time_sec) * 1000)

                self.exchange.options['recvWindow'] = 10000
                api_logger.info(f"Time calibrated. Offset: {time_diff}ms. RecvWindow: 10000ms")
                return True
        except Exception as e:
            api_logger.warning(f"Time calibration failed: {e}")
        return False
    
    def get_klines(self, symbol, interval, limit=200):
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                timeframe = interval if interval else '1h'
                symbol_formatted = symbol.replace('USDT', '/USDT')
                
                ohlcv = self.public_exchange.fetch_ohlcv(symbol_formatted, timeframe=timeframe, limit=limit)
                
                if not ohlcv:
                    api_logger.warning(f"No OHLCV data returned for {symbol}")
                    return None
                
                data = []
                for candle in ohlcv:
                    data.append({
                        'time': int(candle[0]),
                        'open': float(candle[1]),
                        'high': float(candle[2]),
                        'low': float(candle[3]),
                        'close': float(candle[4]),
                        'volume': float(candle[5])
                    })
                
                df = pd.DataFrame(data)
                api_logger.debug(f"Fetched {len(df)} candles for {symbol}")
                return df
            
            except ccxt.NetworkError as e:
                if attempt < max_retries:
                    api_logger.warning(f"Network error fetching klines (attempt {attempt+1}/{max_retries+1}), retrying in 3s...")
                    time.sleep(3)
                    continue
                api_logger.error(f"Network error fetching klines: {e}")
                return None
            except ccxt.ExchangeError as e:
                api_logger.error(f"Exchange error fetching klines: {str(e)[:200]}")
                return None
            except Exception as e:
                api_logger.error(f"Exception fetching klines: {str(e)[:200]}")
                return None
    
    def get_balance(self):
        try:
            balance = self.exchange.fetch_balance()
            
            usdt_balance = balance.get('USDT', {}).get('free', 0)
            total_balance = balance.get('total', {}).get('USDT', 0)
            
            api_logger.info(f"Current USDT balance: ${usdt_balance:.2f}")
            return usdt_balance if usdt_balance > 0 else total_balance
        
        except Exception as e:
            api_logger.error(f"Exception fetching balance: {e}")
            return None
    
    def place_order(self, symbol, side, qty, price=None, order_type='market', stop_loss=None, take_profit=None):
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                symbol_formatted = symbol.replace('USDT', '/USDT')
                
                params = {}
                if order_type.lower() == 'limit' and price:
                    params['price'] = price
                
                order = self.exchange.create_order(
                    symbol_formatted,
                    order_type.lower(),
                    side.lower(),
                    qty,
                    price,
                    params
                )
                
                order_id = order['id']
                api_logger.info(f"Order placed: {side} {qty} {symbol} - Order ID: {order_id}")
                return order_id
            
            except ccxt.ExchangeError as e:
                error_msg = str(e)
                # Timestamp / recvWindow error → recalibrate and retry
                if '-1021' in error_msg and attempt < max_retries:
                    api_logger.warning(f"Timestamp error (attempt {attempt+1}/{max_retries+1}) — recalibrating...")
                    self.calibrate_time()
                    continue
                api_logger.error(f"Exception placing order: {e}")
                return None
            
            except Exception as e:
                api_logger.error(f"Exception placing order: {e}")
                return None
    
    def get_open_positions(self):
        try:
            symbol_formatted = Config.TRADING_SYMBOL.replace('USDT', '/USDT')
            orders = self.exchange.fetch_open_orders(symbol_formatted)
            
            api_logger.debug(f"Found {len(orders)} open orders")
            return orders
        
        except Exception as e:
            api_logger.error(f"Exception fetching open positions: {e}")
            return []
    
    def cancel_order(self, symbol, order_id):
        try:
            symbol_formatted = symbol.replace('USDT', '/USDT')
            self.exchange.cancel_order(order_id, symbol_formatted)
            
            api_logger.info(f"Order cancelled: {order_id}")
            return True
        
        except Exception as e:
            api_logger.error(f"Exception canceling order: {e}")
            return False
    
    def get_recent_trades(self, symbol, limit=50):
        try:
            symbol_formatted = symbol.replace('USDT', '/USDT')
            trades = self.exchange.fetch_my_trades(symbol_formatted, limit=limit)
            
            return trades
        
        except Exception as e:
            api_logger.error(f"Exception fetching trade history: {e}")
            return None
    
    def get_current_price(self, symbol):
        try:
            symbol_formatted = symbol.replace('USDT', '/USDT')
            ticker = self.public_exchange.fetch_ticker(symbol_formatted)
            
            price = float(ticker['last'])
            return price
        
        except Exception as e:
            api_logger.error(f"Exception fetching current price: {e}")
            return None
    
    def get_full_balance(self):
        """Fetch complete balance breakdown from Binance."""
        try:
            balance = self.exchange.fetch_balance()
            
            assets = {}
            for currency, info in balance.get('total', {}).items():
                total = float(info) if isinstance(info, (int, float, str)) else 0
                if total > 0:
                    free = float(balance.get('free', {}).get(currency, 0))
                    used = float(balance.get('used', {}).get(currency, 0))
                    assets[currency] = {
                        'total': total,
                        'free': free,
                        'used': used,
                    }
            
            return assets
        except Exception as e:
            api_logger.error(f"Exception fetching full balance: {e}")
            return None

binance_api = BinanceAPI()
