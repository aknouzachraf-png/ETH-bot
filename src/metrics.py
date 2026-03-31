import numpy as np
import pandas as pd
from config.logger import trading_logger

class Metrics:
    @staticmethod
    def calculate_returns(trades):
        if not trades or len(trades) == 0:
            return pd.Series([])
        
        pnls = [t['pnl'] for t in trades if 'pnl' in t and t['pnl'] is not None]
        if not pnls:
            return pd.Series([])
        
        return pd.Series(pnls)
    
    @staticmethod
    def win_rate(trades):
        if not trades or len(trades) == 0:
            return 0
        
        wins = len([t for t in trades if 'pnl' in t and t['pnl'] and t['pnl'] > 0])
        total = len([t for t in trades if 'pnl' in t and t['pnl'] is not None])
        
        if total == 0:
            return 0
        
        return (wins / total) * 100
    
    @staticmethod
    def profit_factor(trades):
        if not trades or len(trades) == 0:
            return 0
        
        wins = sum([t['pnl'] for t in trades if 'pnl' in t and t['pnl'] and t['pnl'] > 0])
        losses = abs(sum([t['pnl'] for t in trades if 'pnl' in t and t['pnl'] and t['pnl'] < 0]))
        
        if losses == 0:
            return wins if wins > 0 else 0
        
        return wins / losses
    
    @staticmethod
    def avg_win(trades):
        if not trades:
            return 0
        
        wins = [t['pnl'] for t in trades if 'pnl' in t and t['pnl'] and t['pnl'] > 0]
        return sum(wins) / len(wins) if wins else 0
    
    @staticmethod
    def avg_loss(trades):
        if not trades:
            return 0
        
        losses = [t['pnl'] for t in trades if 'pnl' in t and t['pnl'] and t['pnl'] < 0]
        return sum(losses) / len(losses) if losses else 0
    
    @staticmethod
    def max_drawdown(equity_curve):
        if not equity_curve or len(equity_curve) < 2:
            return 0
        
        equity_array = np.array(equity_curve)
        cummax = np.maximum.accumulate(equity_array)
        drawdown = (equity_array - cummax) / cummax
        
        return np.min(drawdown) * 100
    
    @staticmethod
    def sharpe_ratio(trades, risk_free_rate=0.02):
        returns = Metrics.calculate_returns(trades)
        
        if len(returns) < 2:
            return 0
        
        daily_returns = returns / 10000
        excess_returns = daily_returns.mean() - risk_free_rate / 252
        std_returns = daily_returns.std()
        
        if std_returns == 0:
            return 0
        
        return (excess_returns * 252) / (std_returns * np.sqrt(252))
    
    @staticmethod
    def sortino_ratio(trades, risk_free_rate=0.02):
        returns = Metrics.calculate_returns(trades)
        
        if len(returns) < 2:
            return 0
        
        daily_returns = returns / 10000
        excess_returns = daily_returns.mean() - risk_free_rate / 252
        
        downside_returns = daily_returns[daily_returns < 0]
        downside_std = downside_returns.std()
        
        if downside_std == 0:
            return 0
        
        return (excess_returns * 252) / (downside_std * np.sqrt(252))
    
    @staticmethod
    def consecutive_wins(trades):
        if not trades:
            return 0
        
        max_consecutive = 0
        current_consecutive = 0
        
        for trade in trades:
            if 'pnl' in trade and trade['pnl'] and trade['pnl'] > 0:
                current_consecutive += 1
                max_consecutive = max(max_consecutive, current_consecutive)
            else:
                current_consecutive = 0
        
        return max_consecutive
    
    @staticmethod
    def consecutive_losses(trades):
        if not trades:
            return 0
        
        max_consecutive = 0
        current_consecutive = 0
        
        for trade in trades:
            if 'pnl' in trade and trade['pnl'] and trade['pnl'] < 0:
                current_consecutive += 1
                max_consecutive = max(max_consecutive, current_consecutive)
            else:
                current_consecutive = 0
        
        return max_consecutive
    
    @staticmethod
    def get_all_metrics(trades, equity_curve, initial_balance):
        if not trades:
            return {}
        
        closed_trades = [t for t in trades if 'pnl' in t and t['pnl'] is not None]
        
        metrics = {
            'total_trades': len(closed_trades),
            'win_rate': Metrics.win_rate(closed_trades),
            'profit_factor': Metrics.profit_factor(closed_trades),
            'avg_win': Metrics.avg_win(closed_trades),
            'avg_loss': Metrics.avg_loss(closed_trades),
            'max_drawdown': Metrics.max_drawdown(equity_curve),
            'sharpe_ratio': Metrics.sharpe_ratio(closed_trades),
            'sortino_ratio': Metrics.sortino_ratio(closed_trades),
            'consecutive_wins': Metrics.consecutive_wins(closed_trades),
            'consecutive_losses': Metrics.consecutive_losses(closed_trades),
        }
        
        if len(equity_curve) > 0:
            final_balance = equity_curve[-1]
            total_return = ((final_balance - initial_balance) / initial_balance) * 100
            metrics['total_return_percent'] = total_return
            metrics['final_balance'] = final_balance
        
        return metrics

metrics = Metrics()
