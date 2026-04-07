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
  trade_type?: string;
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

export interface QuantAnalysis {
  current_price: number;
  data_points: number;
  date_range: { start: number; end: number };
  averages: {
    sma_20: number | null;
    sma_50: number | null;
    sma_100: number | null;
    sma_200: number | null;
    ema_20: number | null;
    ema_50: number | null;
    ema_100: number | null;
    ema_200: number | null;
  };
  statistics: {
    daily_return_mean: number;
    daily_volatility: number;
    annual_volatility: number;
    sharpe_ratio: number;
    max_drawdown: number;
    all_time_high: number;
    all_time_low: number;
    avg_volume: number;
  };
  prediction_30d: {
    mean: number;
    median: number;
    percentiles: Record<string, number>;
    expected_change_pct: number;
  };
  risk: {
    var_95_pct: number;
    var_99_pct: number;
    cvar_95_pct: number;
    prob_up: number;
    prob_down: number;
    highest_risk_price: number;
    lowest_risk_price: number;
  };
  price_history: { time: number; price: number }[];
  distribution: { price: number; count: number }[];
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

export interface OrderFlowClassification {
  count: number;
  volume: number;
  pct: number;
}

export interface OrderFlowData {
  ready: boolean;
  reason?: string;
  timestamp?: string;
  trade_count?: number;
  taker_buy_vol?: number;
  taker_sell_vol?: number;
  taker_buy_count?: number;
  taker_sell_count?: number;
  volume_delta?: number;
  volume_delta_pct?: number;
  buy_pressure?: number;
  avg_trade_size?: number;
  median_trade_size?: number;
  whale_threshold?: number;
  classifications?: {
    whale: OrderFlowClassification;
    real: OrderFlowClassification;
    market_maker: OrderFlowClassification;
    bot: OrderFlowClassification;
  };
  whale_trades?: { price: number; qty: number; value_usd: number; side: string; time: number }[];
  real_trade_ratio?: number;
  book_bid_vol?: number;
  book_ask_vol?: number;
  book_imbalance_pct?: number;
  book_spread_pct?: number;
  best_bid?: number;
  best_ask?: number;
  bid_walls?: { price: number; qty: number; value_usd: number }[];
  ask_walls?: { price: number; qty: number; value_usd: number }[];
  trades_per_second?: number;
  avg_trades_per_second?: number;
  burst_active?: boolean;
  last_60s_volume?: number;
  last_60s_trades?: number;
  flow_score?: number;
  flow_max_score?: number;
  real_activity?: boolean;
  flow_direction?: string;
  flow_reasons?: string[];
}

export interface BacktestTrade {
  entry_time: number;
  exit_time: number;
  entry_price: number;
  exit_price: number;
  size: number;
  pnl: number;
  pnl_pct: number;
  reason: string;
}

export interface BacktestStats {
  initial_balance: number;
  final_balance: number;
  total_return_pct: number;
  total_pnl: number;
  total_trades: number;
  wins: number;
  losses: number;
  win_rate: number;
  profit_factor: number;
  avg_win: number;
  avg_loss: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  avg_duration_hours: number;
  best_trade: number;
  worst_trade: number;
}

export interface BacktestResult {
  stats: BacktestStats;
  trades: BacktestTrade[];
  equity_curve: { time: number; balance: number }[];
  config: {
    stop_loss_pct: number;
    take_profit_pct: number;
    position_size_pct: number;
    fee_rate: number;
    timeframe: string;
  };
  error?: string;
}

export interface VolatilityData {
  ready: boolean;
  regime: string;
  vol_candle: number;
  vol_recent: number;
  vol_ratio: number;
  atr: number;
  atr_pct: number;
  bb_width: number;
  vol_percentile: number;
  vol_q25: number;
  vol_q50: number;
  vol_q75: number;
}

export interface Indicators {
  score: number;
  signal: number;
  signal_label: string;
  rsi: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_hist: number | null;
  bb_upper: number | null;
  bb_lower: number | null;
  bb_width: number | null;
  atr: number | null;
  ma20: number;
  ma50: number;
  volatility?: VolatilityData;
}
