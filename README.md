ETH/USDT Trading Bot — Binance Demo Mode

Automated ETH/USDT trading bot using Binance Demo API with real-time Telegram alerts and a Streamlit monitoring dashboard.

FEATURES
- Binance Demo Mode trading (demo-api.binance.com)
- MA20/MA50 + BTC confirmation strategy
- 6% daily loss limit enforcement
- Trailing stop loss management
- SQLite trade history database
- Real-time Telegram notifications
- Professional Streamlit dashboard
- 24/7 auto-reconnect capability

REQUIREMENTS
- Python 3.10+
- Binance account with Demo API keys (demo.binance.com)
- Telegram bot token (@BotFather)

INSTALLATION

1. Navigate to project folder
   cd python_botcode

2. Install dependencies
   pip install -r requirements.txt

3. Configure environment
   Copy .env.example to .env and set:
   - BINANCE_API_KEY
   - BINANCE_API_SECRET
   - TELEGRAM_BOT_TOKEN
   - TELEGRAM_USER_ID
   - BINANCE_DEMO_MODE=True

USAGE

Run Trading Bot (24/7):
   python bot_service.py

Run Dashboard (monitoring):
   streamlit run dashboard.py

PROJECT STRUCTURE

config/
    config.py       - Configuration management
    logger.py       - Logging setup

src/
    binance_api.py      - Binance API integration (CCXT)
    trading_engine.py   - Core trading logic
    technical_analysis.py - Signal generation
    risk_manager.py     - Risk controls
    telegram_alerts.py  - Telegram notifications
    database.py         - SQLite operations
    metrics.py          - Performance metrics
    health_check.py     - System health monitoring

dashboard.py    - Streamlit dashboard
bot_service.py  - Main bot service

STRATEGY

BUY SIGNAL (Score >= 3):
  - ETH price > MA50
  - MA20 > MA50
  - Current price > MA20
  - BTC price > MA50

SELL SIGNAL: Score <= 1 OR Stop Loss OR Take Profit

Parameters:
  MA Short: 20 | MA Long: 50
  Stop Loss: 3% | Take Profit: 6%
  Position Size: 50% of balance
  Daily Loss Limit: 6%

TELEGRAM ALERTS
- Buy/Sell signals with price, SL, TP, PnL
- Daily summary (win rate, trades, balance)
- Daily loss limit warnings
- Bot start/stop events
- Error notifications

LOGGING
Logs directory: logs/
- trading.log - Trading actions
- api.log     - API calls
- alerts.log  - Notifications
Logs rotate at 10MB.

DATABASE
SQLite at data/trading_bot.db
- trades, daily_performance, bot_status tables

Generates:
- Win rate and profit factor
- Max drawdown
- Sharpe/Sortino ratios
- Equity curve
- Trade-by-trade analysis

SECURITY

API credentials stored in .env file
Never commit .env to version control
Regenerate API keys regularly
Use read-only API permissions when possible

MONITORING

Dashboard provides:
- Real-time price charts (ETH + BTC)
- Technical indicators (MA20/MA50)
- Trade history with PnL
- Performance metrics
- Equity curve
- Backtesting interface

Access: streamlit run dashboard.py

TROUBLESHOOTING

Bot not trading?
- Check Telegram user ID in .env
- Verify API credentials
- Review logs in logs/trading.log

No price data?
- Check Binance API status
- Verify internet connection
- Check API rate limits

Dashboard not loading?
- Ensure streamlit installed: pip install streamlit
- Run: streamlit run dashboard.py
- Access: http://localhost:8501

Permission denied on Linux?
- chmod +x bot_service.py
- Run with python -m

SUPPORT

Monitor logs: tail -f logs/trading.log
Check database: sqlite3 data/trading_bot.db
Review alerts: Check Telegram group

LICENSE

Proprietary - Internal use only

DISCLAIMER

Trading carries financial risk. Past performance does not guarantee future results.
Test thoroughly with small amounts before scaling.
Use automated stops to limit losses.
Never trade more than you can afford to lose.
