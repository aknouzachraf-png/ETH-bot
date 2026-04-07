import pandas as pd
import numpy as np
from config.config import Config
from config.logger import trading_logger

class TechnicalAnalysis:
    def __init__(self):
        self.ma_short = Config.MA_SHORT
        self.ma_long = Config.MA_LONG
    
    def add_moving_averages(self, df):
        df['MA20'] = df['close'].rolling(window=self.ma_short).mean()
        df['MA50'] = df['close'].rolling(window=self.ma_long).mean()
        return df
    
    # ---------- RSI ----------
    def add_rsi(self, df, period=14):
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        avg_gain = gain.rolling(window=period, min_periods=period).mean()
        avg_loss = loss.rolling(window=period, min_periods=period).mean()
        rs = avg_gain / avg_loss
        df['RSI'] = 100 - (100 / (1 + rs))
        return df
    
    # ---------- MACD ----------
    def add_macd(self, df, fast=12, slow=26, signal=9):
        ema_fast = df['close'].ewm(span=fast, adjust=False).mean()
        ema_slow = df['close'].ewm(span=slow, adjust=False).mean()
        df['MACD'] = ema_fast - ema_slow
        df['MACD_signal'] = df['MACD'].ewm(span=signal, adjust=False).mean()
        df['MACD_hist'] = df['MACD'] - df['MACD_signal']
        return df
    
    # ---------- Bollinger Bands ----------
    def add_bollinger_bands(self, df, period=20, std_dev=2):
        df['BB_mid'] = df['close'].rolling(window=period).mean()
        rolling_std = df['close'].rolling(window=period).std()
        df['BB_upper'] = df['BB_mid'] + (rolling_std * std_dev)
        df['BB_lower'] = df['BB_mid'] - (rolling_std * std_dev)
        df['BB_width'] = (df['BB_upper'] - df['BB_lower']) / df['BB_mid'] * 100
        return df
    
    # ---------- ATR (Average True Range) ----------
    def add_atr(self, df, period=14):
        high = df['high']
        low = df['low']
        close = df['close']
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        df['ATR'] = tr.rolling(window=period).mean()
        return df
    
    # ---------- Volatility Analysis ----------
    def compute_volatility(self, df):
        """
        Compute volatility metrics and classify the regime.
        Returns dict with vol metrics + regime (LOW / NORMAL / HIGH / EXTREME).
        Uses: ATR%, BB width, returns-based vol, vol ratio (recent vs historical).
        """
        closes = df['close'].values
        if len(closes) < 50:
            return {"regime": "UNKNOWN", "ready": False}
        
        # Log-returns based volatility
        returns = np.diff(np.log(closes))
        vol_full = float(np.std(returns) * 100)  # full-period candle vol
        vol_recent = float(np.std(returns[-20:]) * 100) if len(returns) >= 20 else vol_full
        vol_ratio = vol_recent / vol_full if vol_full > 0 else 1.0
        
        # ATR % of price
        last = df.iloc[-1]
        atr = float(last.get('ATR', 0)) if not np.isnan(last.get('ATR', 0)) else 0
        atr_pct = (atr / closes[-1] * 100) if closes[-1] > 0 else 0
        
        # BB width
        bb_width = float(last.get('BB_width', 0)) if not np.isnan(last.get('BB_width', 0)) else 0
        
        # Rolling 20-candle vol percentile over entire dataset
        if len(returns) >= 50:
            rolling_vols = []
            for i in range(20, len(returns)):
                rv = float(np.std(returns[i-20:i]) * 100)
                rolling_vols.append(rv)
            q25, q50, q75 = np.percentile(rolling_vols, [25, 50, 75])
            pctile = sum(1 for v in rolling_vols if v <= vol_recent) / len(rolling_vols) * 100
        else:
            q25 = q50 = q75 = vol_full
            pctile = 50.0
        
        # Classify regime
        if vol_recent <= q25 * 0.8 or pctile < 15:
            regime = "LOW"
        elif vol_recent <= q50:
            regime = "NORMAL"
        elif vol_recent <= q75 * 1.2:
            regime = "HIGH"
        else:
            regime = "EXTREME"
        
        return {
            "ready": True,
            "regime": regime,
            "vol_candle": round(vol_full, 4),
            "vol_recent": round(vol_recent, 4),
            "vol_ratio": round(vol_ratio, 2),
            "atr": round(atr, 2),
            "atr_pct": round(atr_pct, 3),
            "bb_width": round(bb_width, 3),
            "vol_percentile": round(pctile, 1),
            "vol_q25": round(q25, 4),
            "vol_q50": round(q50, 4),
            "vol_q75": round(q75, 4),
        }
    
    def compute_score(self, eth_row, btc_row):
        """Enhanced scoring: 0-8 scale using MA + RSI + MACD + Bollinger Bands."""
        score = 0
        
        # --- Original MA signals (4 points max) ---
        if eth_row['close'] > eth_row['MA50']:
            score += 1
        if eth_row['MA20'] > eth_row['MA50']:
            score += 1
        if eth_row['close'] > eth_row['MA20']:
            score += 1
        if btc_row['close'] > btc_row['MA50']:
            score += 1
        
        # --- RSI signal (1 point) ---
        rsi = eth_row.get('RSI')
        if rsi is not None and not np.isnan(rsi):
            if rsi < 30:       # Oversold — bullish
                score += 1
            elif rsi > 70:     # Overbought — bearish, subtract
                score -= 1
        
        # --- MACD signal (1 point) ---
        macd_hist = eth_row.get('MACD_hist')
        if macd_hist is not None and not np.isnan(macd_hist):
            if macd_hist > 0:   # MACD above signal line — bullish
                score += 1
            elif macd_hist < 0: # MACD below signal line — bearish
                score -= 1
        
        # --- Bollinger Bands signal (1 point) ---
        bb_lower = eth_row.get('BB_lower')
        bb_upper = eth_row.get('BB_upper')
        if bb_lower is not None and bb_upper is not None:
            if not np.isnan(bb_lower) and not np.isnan(bb_upper):
                if eth_row['close'] <= bb_lower:   # At lower band — bullish bounce
                    score += 1
                elif eth_row['close'] >= bb_upper:  # At upper band — bearish reversal
                    score -= 1
        
        return max(score, 0)  # Floor at 0
    
    def generate_signals(self, eth_df, btc_df):
        if eth_df is None or btc_df is None:
            trading_logger.error("Invalid dataframes for signal generation")
            return None
        
        # Add all indicators
        eth_df = self.add_moving_averages(eth_df)
        eth_df = self.add_rsi(eth_df)
        eth_df = self.add_macd(eth_df)
        eth_df = self.add_bollinger_bands(eth_df)
        eth_df = self.add_atr(eth_df)
        btc_df = self.add_moving_averages(btc_df)
        
        # Drop rows with NaN from indicator warmup
        eth_df = eth_df.dropna(subset=['MA20', 'MA50'])
        btc_df = btc_df.dropna(subset=['MA20', 'MA50'])
        
        if len(eth_df) == 0 or len(btc_df) == 0:
            trading_logger.error("DataFrames empty after adding indicators")
            return None
        
        min_len = min(len(eth_df), len(btc_df))
        eth_df = eth_df.tail(min_len).reset_index(drop=True)
        btc_df = btc_df.tail(min_len).reset_index(drop=True)
        
        scores = []
        for i in range(len(eth_df)):
            score = self.compute_score(eth_df.iloc[i], btc_df.iloc[i])
            scores.append(score)
        
        eth_df['score'] = scores
        eth_df['signal'] = 0
        # New thresholds: buy ≥5 (out of ~7 max), sell ≤1
        eth_df.loc[eth_df['score'] >= 5, 'signal'] = 1
        eth_df.loc[eth_df['score'] <= 1, 'signal'] = -1
        
        last = eth_df.iloc[-1]
        trading_logger.debug(
            f"Signals generated. Score={int(last['score'])} | RSI={last.get('RSI', 0):.1f} | "
            f"MACD_hist={last.get('MACD_hist', 0):.4f} | BB_width={last.get('BB_width', 0):.2f}% | "
            f"ATR={last.get('ATR', 0):.2f} | "
            f"Buy signals: {(eth_df['signal']==1).sum()}, Sell signals: {(eth_df['signal']==-1).sum()}"
        )
        
        return eth_df
    
    def get_current_signal(self, eth_df):
        if eth_df is None or len(eth_df) == 0:
            return 0
        return int(eth_df.iloc[-1]['signal'])
    
    def get_current_indicators(self, eth_df):
        """Return current indicator values for logging/dashboard."""
        if eth_df is None or len(eth_df) == 0:
            return {}
        last = eth_df.iloc[-1]
        vol_data = self.compute_volatility(eth_df)
        return {
            'score': int(last.get('score', 0)),
            'rsi': round(float(last.get('RSI', 0)), 2) if not np.isnan(last.get('RSI', 0)) else None,
            'macd': round(float(last.get('MACD', 0)), 4) if not np.isnan(last.get('MACD', 0)) else None,
            'macd_signal': round(float(last.get('MACD_signal', 0)), 4) if not np.isnan(last.get('MACD_signal', 0)) else None,
            'macd_hist': round(float(last.get('MACD_hist', 0)), 4) if not np.isnan(last.get('MACD_hist', 0)) else None,
            'bb_upper': round(float(last.get('BB_upper', 0)), 2) if not np.isnan(last.get('BB_upper', 0)) else None,
            'bb_lower': round(float(last.get('BB_lower', 0)), 2) if not np.isnan(last.get('BB_lower', 0)) else None,
            'bb_width': round(float(last.get('BB_width', 0)), 2) if not np.isnan(last.get('BB_width', 0)) else None,
            'atr': round(float(last.get('ATR', 0)), 2) if not np.isnan(last.get('ATR', 0)) else None,
            'ma20': round(float(last.get('MA20', 0)), 2),
            'ma50': round(float(last.get('MA50', 0)), 2),
            'volatility': vol_data,
        }
    
    def is_uptrend(self, df):
        if df is None or len(df) < 2:
            return False
        current = df.iloc[-1]
        return current['close'] > current['MA50'] and current['MA20'] > current['MA50']
    
    def is_downtrend(self, df):
        if df is None or len(df) < 2:
            return False
        current = df.iloc[-1]
        return current['close'] < current['MA50'] and current['MA20'] < current['MA50']

ta = TechnicalAnalysis()
