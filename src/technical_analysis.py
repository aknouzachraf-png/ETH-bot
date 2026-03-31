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
        return df.dropna()
    
    def compute_score(self, eth_row, btc_row):
        score = 0
        
        if eth_row['close'] > eth_row['MA50']:
            score += 1
        if eth_row['MA20'] > eth_row['MA50']:
            score += 1
        if eth_row['close'] > eth_row['MA20']:
            score += 1
        if btc_row['close'] > btc_row['MA50']:
            score += 1
        
        return score
    
    def generate_signals(self, eth_df, btc_df):
        if eth_df is None or btc_df is None:
            trading_logger.error("Invalid dataframes for signal generation")
            return None
        
        eth_df = self.add_moving_averages(eth_df)
        btc_df = self.add_moving_averages(btc_df)
        
        if len(eth_df) == 0 or len(btc_df) == 0:
            trading_logger.error("DataFrames empty after adding moving averages")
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
        eth_df.loc[eth_df['score'] >= 3, 'signal'] = 1
        eth_df.loc[eth_df['score'] <= 1, 'signal'] = -1
        
        trading_logger.debug(f"Signals generated. Buy signals: {(eth_df['signal']==1).sum()}, Sell signals: {(eth_df['signal']==-1).sum()}")
        
        return eth_df
    
    def get_current_signal(self, eth_df):
        if eth_df is None or len(eth_df) == 0:
            return 0
        return int(eth_df.iloc[-1]['signal'])
    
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
