import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.config import Config
from config.logger import trading_logger
from src.trading_engine import engine

def main():
    try:
        Config.validate()
        trading_logger.info("Starting Trading Bot Service")
        engine.run()
    except Exception as e:
        trading_logger.critical(f"Failed to start bot: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
