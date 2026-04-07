import sqlite3
from datetime import datetime
from pathlib import Path
from config.config import Config
from config.logger import trading_logger

class Database:
    def __init__(self):
        self.db_path = Config.DATABASE_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_database()
    
    def get_connection(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn
    
    def init_database(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                trade_type TEXT NOT NULL,
                entry_price REAL NOT NULL,
                exit_price REAL,
                size REAL NOT NULL,
                capital REAL NOT NULL,
                pnl REAL,
                pnl_percent REAL,
                entry_fee REAL NOT NULL,
                exit_fee REAL,
                stop_loss REAL NOT NULL,
                take_profit REAL NOT NULL,
                status TEXT NOT NULL,
                duration_hours REAL
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT UNIQUE NOT NULL,
                daily_pnl REAL,
                daily_return REAL,
                num_trades INTEGER,
                win_count INTEGER,
                loss_count INTEGER,
                max_drawdown REAL
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bot_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                balance REAL NOT NULL,
                position_open INTEGER,
                daily_loss REAL,
                error_message TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        
        conn.commit()
        conn.close()
        trading_logger.info("Database initialized successfully")
    
    def log_trade(self, trade_data):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT INTO trades (
                    timestamp, trade_type, entry_price, exit_price, size, capital,
                    pnl, pnl_percent, entry_fee, exit_fee, stop_loss, take_profit,
                    status, duration_hours
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                trade_data['timestamp'],
                trade_data['type'],
                trade_data['entry_price'],
                trade_data.get('exit_price'),
                trade_data['size'],
                trade_data['capital'],
                trade_data.get('pnl'),
                trade_data.get('pnl_percent'),
                trade_data['entry_fee'],
                trade_data.get('exit_fee'),
                trade_data['stop_loss'],
                trade_data['take_profit'],
                trade_data['status'],
                trade_data.get('duration_hours')
            ))
            conn.commit()
            trading_logger.info(f"Trade logged: {trade_data['type']} at {trade_data['entry_price']}")
        except Exception as e:
            trading_logger.error(f"Error logging trade: {e}")
        finally:
            conn.close()
    
    def log_bot_status(self, balance, position_open, daily_loss, error_message=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT INTO bot_status (timestamp, status, balance, position_open, daily_loss, error_message)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                datetime.now().isoformat(),
                'active' if not error_message else 'error',
                balance,
                1 if position_open else 0,
                daily_loss,
                error_message
            ))
            conn.commit()
        except Exception as e:
            trading_logger.error(f"Error logging bot status: {e}")
        finally:
            conn.close()
    
    def get_today_trades(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute('''
            SELECT * FROM trades WHERE timestamp LIKE ? ORDER BY timestamp DESC
        ''', (f'{today}%',))
        
        trades = cursor.fetchall()
        conn.close()
        return trades
    
    def get_daily_pnl(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute('''
            SELECT SUM(pnl) FROM trades WHERE timestamp LIKE ? AND status = 'closed'
        ''', (f'{today}%',))
        
        result = cursor.fetchone()
        conn.close()
        return result[0] or 0
    
    def get_all_trades(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM trades WHERE status = "closed" ORDER BY timestamp DESC')
        trades = cursor.fetchall()
        conn.close()
        return trades
    
    def update_trade_exit(self, trade_id, exit_price, pnl, pnl_percent, exit_fee, duration_hours):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                UPDATE trades
                SET exit_price = ?, pnl = ?, pnl_percent = ?, exit_fee = ?, duration_hours = ?, status = 'closed'
                WHERE id = ?
            ''', (exit_price, pnl, pnl_percent, exit_fee, duration_hours, trade_id))
            conn.commit()
            trading_logger.info(f"Trade {trade_id} closed with PnL: {pnl}")
        except Exception as e:
            trading_logger.error(f"Error updating trade: {e}")
        finally:
            conn.close()
    
    def save_setting(self, key, value):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (key, str(value), datetime.now().isoformat())
            )
            conn.commit()
        except Exception as e:
            trading_logger.error(f"Error saving setting {key}: {e}")
        finally:
            conn.close()
    
    def load_setting(self, key, default=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT value FROM settings WHERE key=?", (key,))
            row = cursor.fetchone()
            return row['value'] if row else default
        except Exception as e:
            trading_logger.error(f"Error loading setting {key}: {e}")
            return default
        finally:
            conn.close()
    
    def load_all_settings(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT key, value FROM settings")
            rows = cursor.fetchall()
            return {row['key']: row['value'] for row in rows}
        except Exception as e:
            trading_logger.error(f"Error loading settings: {e}")
            return {}
        finally:
            conn.close()
    
    def save_all_settings(self, settings_dict):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            for key, value in settings_dict.items():
                cursor.execute(
                    "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, str(value), datetime.now().isoformat())
                )
            conn.commit()
        except Exception as e:
            trading_logger.error(f"Error saving settings: {e}")
        finally:
            conn.close()

db = Database()
