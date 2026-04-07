"""
Multi-Timeframe Scanner & Opportunity Ranker
=============================================
Scans 7 timeframes, detects market mode, filters by mode + global trend,
ranks opportunities, and returns the single best trade setup.
"""

import time
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from config.config import Config
from config.logger import trading_logger
from src.binance_api import binance_api
from src.technical_analysis import ta


# ── Timeframe groups ──

SCALPING_TFS = ["1m", "3m", "5m"]
INTRADAY_TFS = ["15m", "30m"]
SWING_TFS = ["1h", "4h"]
ALL_TIMEFRAMES = SCALPING_TFS + INTRADAY_TFS + SWING_TFS  # 7 total

# ── Dynamic SL / TP per timeframe ──

TF_RISK = {
    "1m":  {"sl": 0.005, "tp": 0.010},
    "3m":  {"sl": 0.007, "tp": 0.015},
    "5m":  {"sl": 0.010, "tp": 0.020},
    "15m": {"sl": 0.020, "tp": 0.040},
    "30m": {"sl": 0.025, "tp": 0.050},
    "1h":  {"sl": 0.030, "tp": 0.060},
    "4h":  {"sl": 0.040, "tp": 0.080},
}

# ── Thresholds (tuned from real score distribution) ──

BUY_THRESHOLD = 4    # score ≥ 4 → BUY signal
SELL_THRESHOLD = 1   # score ≤ 1 → SELL signal


class TimeframeAnalysis:
    """Result of analyzing a single timeframe."""
    __slots__ = (
        "timeframe", "score", "signal", "trend", "atr", "atr_pct",
        "bb_width", "rsi", "macd_hist", "confidence", "price", "timestamp",
    )

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)

    def to_dict(self):
        return {s: getattr(self, s, None) for s in self.__slots__}


class Opportunity:
    """A ranked trading opportunity."""
    __slots__ = (
        "timeframe", "signal", "score", "rank_score", "trend",
        "confidence", "price", "sl", "tp", "sl_pct", "tp_pct",
        "atr_pct", "bb_width", "macd_hist", "rsi",
    )

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)

    def to_dict(self):
        return {s: getattr(self, s, None) for s in self.__slots__}


class MTFScanner:
    """
    Multi-Timeframe Scanner.

    Lifecycle per cycle:
        1. scan_all()          → populate self.analyses
        2. detect_market_mode()→ set self.market_mode
        3. filter_signals()    → apply mode + global-trend filter
        4. rank_opportunities()→ pick best opportunity
    """

    def __init__(self, symbol: str = None):
        self.symbol = symbol or Config.TRADING_SYMBOL
        self.btc_symbol = "BTCUSDT"
        self.analyses: dict[str, TimeframeAnalysis] = {}
        self.opportunities: list[Opportunity] = []
        self.best_opportunity: Opportunity | None = None
        self.market_mode: str = "INTRADAY"  # SCALPING / INTRADAY / SWING
        self.global_trend: str = "NEUTRAL"  # BULLISH / BEARISH / NEUTRAL
        self.last_scan_time: datetime | None = None
        self.scan_errors: list[str] = []

    # ─────────────────────────────────────────────
    # 1. TIMEFRAME ANALYSIS
    # ─────────────────────────────────────────────

    def analyze_timeframe(self, timeframe: str) -> TimeframeAnalysis | None:
        """
        Fetch data for *timeframe*, compute indicators, return structured analysis.
        Uses the public exchange for market data.
        """
        try:
            eth_df = binance_api.get_klines(self.symbol, timeframe, limit=200)
            btc_df = binance_api.get_klines(self.btc_symbol, timeframe, limit=200)

            if eth_df is None or btc_df is None:
                return None

            # Add all indicators via existing TA module
            eth_df = ta.add_moving_averages(eth_df)
            eth_df = ta.add_rsi(eth_df)
            eth_df = ta.add_macd(eth_df)
            eth_df = ta.add_bollinger_bands(eth_df)
            eth_df = ta.add_atr(eth_df)
            btc_df = ta.add_moving_averages(btc_df)

            eth_df = eth_df.dropna(subset=["MA20", "MA50"])
            btc_df = btc_df.dropna(subset=["MA20", "MA50"])

            if len(eth_df) == 0 or len(btc_df) == 0:
                return None

            last_eth = eth_df.iloc[-1]
            last_btc = btc_df.iloc[-1]

            # Score using existing logic
            score = ta.compute_score(last_eth, last_btc)

            # Determine signal
            if score >= BUY_THRESHOLD:
                signal = "BUY"
            elif score <= SELL_THRESHOLD:
                signal = "SELL"
            else:
                signal = "NONE"

            # Trend classification
            ma20 = float(last_eth["MA20"])
            ma50 = float(last_eth["MA50"])
            close = float(last_eth["close"])
            if close > ma50 and ma20 > ma50:
                trend = "BULLISH"
            elif close < ma50 and ma20 < ma50:
                trend = "BEARISH"
            else:
                trend = "NEUTRAL"

            # Extract indicator values safely
            def safe(val):
                if val is None:
                    return 0.0
                v = float(val)
                return 0.0 if np.isnan(v) else v

            atr = safe(last_eth.get("ATR"))
            atr_pct = (atr / close * 100) if close > 0 else 0
            bb_width = safe(last_eth.get("BB_width"))
            rsi = safe(last_eth.get("RSI"))
            macd_hist = safe(last_eth.get("MACD_hist"))

            # Confidence: composite 0-100
            confidence = self._compute_confidence(score, rsi, macd_hist, bb_width, trend)

            return TimeframeAnalysis(
                timeframe=timeframe,
                score=score,
                signal=signal,
                trend=trend,
                atr=round(atr, 4),
                atr_pct=round(atr_pct, 3),
                bb_width=round(bb_width, 3),
                rsi=round(rsi, 2),
                macd_hist=round(macd_hist, 6),
                confidence=round(confidence, 1),
                price=round(close, 2),
                timestamp=datetime.now().isoformat(),
            )

        except Exception as e:
            trading_logger.warning(f"MTF analyze {timeframe} failed: {e}")
            return None

    @staticmethod
    def _compute_confidence(score, rsi, macd_hist, bb_width, trend) -> float:
        """0-100 confidence score combining multiple factors."""
        c = 0.0
        # Score contribution (max 40)
        c += min(score / 7, 1.0) * 40
        # RSI confirmation (max 20) — stronger near extremes
        if rsi < 30 or rsi > 70:
            c += 20
        elif rsi < 40 or rsi > 60:
            c += 10
        # MACD magnitude (max 20)
        if abs(macd_hist) > 0:
            c += min(abs(macd_hist) / 5, 1.0) * 20
        # Trend clarity (max 20)
        if trend in ("BULLISH", "BEARISH"):
            c += 20
        return min(c, 100.0)

    # ─────────────────────────────────────────────
    # 2. SCAN ALL TIMEFRAMES
    # ─────────────────────────────────────────────

    def scan_all(self) -> dict[str, TimeframeAnalysis]:
        """Scan every timeframe sequentially (rate-limit safe)."""
        self.analyses.clear()
        self.scan_errors.clear()
        self.last_scan_time = datetime.now()

        for tf in ALL_TIMEFRAMES:
            result = self.analyze_timeframe(tf)
            if result is not None:
                self.analyses[tf] = result
            else:
                self.scan_errors.append(tf)
            # Small delay to stay within Binance rate limits
            time.sleep(0.3)

        # Update global trend from higher TFs
        self._update_global_trend()

        trading_logger.info(
            f"MTF scan complete: {len(self.analyses)}/{len(ALL_TIMEFRAMES)} TFs | "
            f"mode={self.market_mode} | global_trend={self.global_trend}"
        )

        return self.analyses

    def _update_global_trend(self):
        """Derive global trend from 1h + 4h timeframes."""
        htf_trends = []
        for tf in ("1h", "4h"):
            a = self.analyses.get(tf)
            if a:
                htf_trends.append(a.trend)

        if not htf_trends:
            self.global_trend = "NEUTRAL"
        elif all(t == "BULLISH" for t in htf_trends):
            self.global_trend = "BULLISH"
        elif all(t == "BEARISH" for t in htf_trends):
            self.global_trend = "BEARISH"
        elif "BULLISH" in htf_trends and "BEARISH" not in htf_trends:
            self.global_trend = "BULLISH"
        elif "BEARISH" in htf_trends and "BULLISH" not in htf_trends:
            self.global_trend = "BEARISH"
        else:
            self.global_trend = "NEUTRAL"

    # ─────────────────────────────────────────────
    # 3. MARKET MODE DETECTION
    # ─────────────────────────────────────────────

    def detect_market_mode(self) -> str:
        """
        Classify current market as SCALPING / INTRADAY / SWING.

        LOW ATR + narrow BB  → SCALPING  (range-bound, tight moves)
        HIGH ATR + strong 1h/4h trend → SWING
        Else → INTRADAY
        """
        # Gather ATR% and BB width from multiple TFs
        atr_pcts = []
        bb_widths = []
        for a in self.analyses.values():
            atr_pcts.append(a.atr_pct)
            bb_widths.append(a.bb_width)

        if not atr_pcts:
            self.market_mode = "INTRADAY"
            return self.market_mode

        avg_atr = np.mean(atr_pcts)
        avg_bb = np.mean(bb_widths)

        # Check for strong higher-TF trend
        htf_trend_strong = False
        for tf in ("1h", "4h"):
            a = self.analyses.get(tf)
            if a and a.trend in ("BULLISH", "BEARISH") and a.score >= 3:
                htf_trend_strong = True
                break

        # Thresholds (empirically tuned)
        if avg_atr < 0.3 and avg_bb < 1.5:
            self.market_mode = "SCALPING"
        elif (avg_atr > 1.0 or avg_bb > 3.0) and htf_trend_strong:
            self.market_mode = "SWING"
        else:
            self.market_mode = "INTRADAY"

        return self.market_mode

    # ─────────────────────────────────────────────
    # 4. FILTER SIGNALS BY MODE + GLOBAL TREND
    # ─────────────────────────────────────────────

    def filter_signals(self) -> list[Opportunity]:
        """
        Filter valid signals by:
          - Market mode → only allow matching timeframe group
          - Global trend → reject counter-trend entries
        Returns list of valid Opportunity objects.
        """
        mode_tfs = {
            "SCALPING": SCALPING_TFS,
            "INTRADAY": INTRADAY_TFS,
            "SWING": SWING_TFS,
        }
        allowed = mode_tfs.get(self.market_mode, INTRADAY_TFS)

        self.opportunities = []

        for tf, analysis in self.analyses.items():
            # Only allow timeframes matching current mode
            if tf not in allowed:
                trading_logger.debug(
                    f"  {tf}: REJECTED (mode={self.market_mode}, tf not in {allowed})"
                )
                continue

            # Must have a signal
            if analysis.signal == "NONE":
                trading_logger.debug(f"  {tf}: REJECTED (no signal, score={analysis.score})")
                continue

            # Global trend filter
            if analysis.signal == "BUY" and self.global_trend == "BEARISH":
                trading_logger.debug(f"  {tf}: REJECTED BUY (global trend BEARISH)")
                continue
            if analysis.signal == "SELL" and self.global_trend == "BULLISH":
                trading_logger.debug(f"  {tf}: REJECTED SELL (global trend BULLISH)")
                continue

            # Passed all filters — create opportunity
            risk = TF_RISK.get(tf, TF_RISK["1h"])
            opp = Opportunity(
                timeframe=tf,
                signal=analysis.signal,
                score=analysis.score,
                rank_score=0.0,  # computed in ranking step
                trend=analysis.trend,
                confidence=analysis.confidence,
                price=analysis.price,
                sl=round(analysis.price * (1 - risk["sl"]), 2) if analysis.signal == "BUY"
                    else round(analysis.price * (1 + risk["sl"]), 2),
                tp=round(analysis.price * (1 + risk["tp"]), 2) if analysis.signal == "BUY"
                    else round(analysis.price * (1 - risk["tp"]), 2),
                sl_pct=risk["sl"] * 100,
                tp_pct=risk["tp"] * 100,
                atr_pct=analysis.atr_pct,
                bb_width=analysis.bb_width,
                macd_hist=analysis.macd_hist,
                rsi=analysis.rsi,
            )
            self.opportunities.append(opp)
            trading_logger.debug(
                f"  {tf}: ACCEPTED {analysis.signal} score={analysis.score} "
                f"conf={analysis.confidence} trend={analysis.trend}"
            )

        return self.opportunities

    # ─────────────────────────────────────────────
    # 5. RANK OPPORTUNITIES
    # ─────────────────────────────────────────────

    def rank_opportunities(self) -> Opportunity | None:
        """
        Score each opportunity and return the BEST one.

        Rank factors:
          - Signal score         (weight 30%)
          - Trend alignment      (weight 25%)
          - Volatility / ATR     (weight 15%)
          - Momentum / MACD      (weight 15%)
          - BB expansion         (weight 15%)
        """
        if not self.opportunities:
            self.best_opportunity = None
            return None

        for opp in self.opportunities:
            rs = 0.0

            # Signal score (0-7 → 0-100)
            rs += (min(opp.score / 7, 1.0) * 100) * 0.30

            # Trend alignment: signal agrees with local + global trend
            trend_bonus = 0
            if opp.signal == "BUY" and opp.trend == "BULLISH":
                trend_bonus = 100
            elif opp.signal == "SELL" and opp.trend == "BEARISH":
                trend_bonus = 100
            elif opp.trend == "NEUTRAL":
                trend_bonus = 50
            rs += trend_bonus * 0.25

            # Volatility (ATR%) — moderate vol is best
            if 0.3 <= opp.atr_pct <= 2.0:
                vol_score = 100
            elif opp.atr_pct < 0.3:
                vol_score = 40  # too quiet
            else:
                vol_score = 60  # too wild but tradable
            rs += vol_score * 0.15

            # Momentum — strong MACD histogram in direction of signal
            if opp.signal == "BUY" and opp.macd_hist > 0:
                mom = min(abs(opp.macd_hist) / 3, 1.0) * 100
            elif opp.signal == "SELL" and opp.macd_hist < 0:
                mom = min(abs(opp.macd_hist) / 3, 1.0) * 100
            else:
                mom = 20
            rs += mom * 0.15

            # BB expansion — wider = more room to move
            if opp.bb_width > 2.0:
                bb_score = 100
            elif opp.bb_width > 1.0:
                bb_score = 70
            else:
                bb_score = 40
            rs += bb_score * 0.15

            opp.rank_score = round(rs, 2)

        # Sort descending by rank_score
        self.opportunities.sort(key=lambda o: o.rank_score, reverse=True)
        self.best_opportunity = self.opportunities[0]

        trading_logger.info(
            f"MTF ranked {len(self.opportunities)} opportunities | "
            f"BEST: {self.best_opportunity.timeframe} {self.best_opportunity.signal} "
            f"rank={self.best_opportunity.rank_score:.1f} score={self.best_opportunity.score} "
            f"conf={self.best_opportunity.confidence}"
        )

        return self.best_opportunity

    # ─────────────────────────────────────────────
    # FULL SCAN PIPELINE
    # ─────────────────────────────────────────────

    def run_full_scan(self) -> Opportunity | None:
        """
        Execute the complete scan pipeline:
        1. Scan all timeframes
        2. Detect market mode
        3. Filter signals
        4. Rank and pick best
        """
        trading_logger.info("═══ MTF SCAN START ═══")

        # 1. Scan
        self.scan_all()

        if not self.analyses:
            trading_logger.warning("MTF: No timeframes analyzed successfully")
            return None

        # Log all TF results
        for tf in ALL_TIMEFRAMES:
            a = self.analyses.get(tf)
            if a:
                trading_logger.info(
                    f"  [{tf:>3s}] score={a.score} signal={a.signal:>4s} "
                    f"trend={a.trend:>7s} RSI={a.rsi:5.1f} MACD_h={a.macd_hist:+.4f} "
                    f"ATR%={a.atr_pct:.3f} BB_w={a.bb_width:.2f} conf={a.confidence:.0f}"
                )
            else:
                trading_logger.info(f"  [{tf:>3s}] FAILED")

        # 2. Detect mode
        self.detect_market_mode()
        trading_logger.info(f"  Market mode: {self.market_mode} | Global trend: {self.global_trend}")

        # 3. Filter
        valid = self.filter_signals()
        trading_logger.info(f"  Valid opportunities after filter: {len(valid)}")

        # 4. Rank
        best = self.rank_opportunities()

        if best:
            trading_logger.info(
                f"  ★ BEST: {best.timeframe} {best.signal} @ ${best.price:.2f} "
                f"| rank={best.rank_score:.1f} | SL={best.sl_pct:.1f}% TP={best.tp_pct:.1f}% "
                f"| SL=${best.sl:.2f} TP=${best.tp:.2f}"
            )
        else:
            trading_logger.info("  ★ No valid opportunity found")

        trading_logger.info("═══ MTF SCAN END ═══")
        return best

    # ─────────────────────────────────────────────
    # DATA FOR DASHBOARD / API
    # ─────────────────────────────────────────────

    def get_scan_summary(self) -> dict:
        """Return full scan state for the API / dashboard."""
        return {
            "last_scan": self.last_scan_time.isoformat() if self.last_scan_time else None,
            "market_mode": self.market_mode,
            "global_trend": self.global_trend,
            "timeframes": {
                tf: a.to_dict() for tf, a in self.analyses.items()
            },
            "opportunities": [o.to_dict() for o in self.opportunities],
            "best_opportunity": self.best_opportunity.to_dict() if self.best_opportunity else None,
            "scan_errors": self.scan_errors,
        }


# Global instance
mtf_scanner = MTFScanner()
