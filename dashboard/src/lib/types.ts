export interface Overview {
  balance: number;
  daily_pnl: number;
  total_pnl: number;
  total_trades: number;
  today_trades: number;
  win_rate: number;
  position_open: boolean;
  bot_running: boolean;
  last_update: string | null;
  daily_loss: number;
}

export interface Trade {
  id: number;
  symbol: string;
  side: string;
  entry_price: number;
  exit_price: number | null;
  size: number;
  pnl: number | null;
  status: string;
  timestamp: string;
  close_timestamp: string | null;
  stop_loss: number | null;
  take_profit: number | null;
}

export interface Performance {
  total_trades: number;
  wins: number;
  losses: number;
  win_rate: number;
  profit_factor: number;
  avg_win: number;
  avg_loss: number;
  total_pnl: number;
  equity_curve: { timestamp: string; balance: number }[];
  trades: Trade[];
}

export interface OHLCV {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface Risk {
  balance: number;
  daily_loss: number;
  daily_limit: number;
  risk_usage: number;
  stop_loss_percent: number;
  take_profit_percent: number;
  position_size_percent: number;
  daily_loss_limit_percent: number;
  can_trade: boolean;
}

export interface TelegramEntry {
  timestamp: string;
  level: string;
  message: string;
}

export interface Health {
  api_connected: boolean;
  api_latency_ms: number;
  database_connected: boolean;
  bot_running: boolean;
  bot_pid: number | null;
  uptime: string;
  recent_errors: string[];
}

export interface Settings {
  trading_symbol: string;
  timeframe: string;
  stop_loss_percent: number;
  take_profit_percent: number;
  position_size_percent: number;
  daily_loss_limit_percent: number;
  initial_balance: number;
  demo_mode: boolean;
  testnet: boolean;
  ma_short: number;
  ma_long: number;
}

export interface BotStatus {
  running: boolean;
  pid: number | null;
}

export interface TickerData {
  type: string;
  symbol: string;
  price: number;
  change: number;
  high: number;
  low: number;
  volume: number;
  time: string;
}
