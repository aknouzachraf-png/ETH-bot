"use client";
import { useEffect, useState, useCallback, useRef } from "react";
import { api, createPriceSocket } from "@/lib/api";
import type { OrderFlowData, VolatilityData } from "@/lib/types";

function fmt(n: number | null | undefined, d = 2) {
  if (n == null) return "—";
  return n.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
}

interface LiveTrade {
  price: number;
  qty: number;
  side: string;
  time: number;
}

export default function OrderFlowPage() {
  const [data, setData] = useState<OrderFlowData | null>(null);
  const [loading, setLoading] = useState(true);
  const [liveTrades, setLiveTrades] = useState<LiveTrade[]>([]);
  const tradesRef = useRef<LiveTrade[]>([]);
  const [refreshInterval, setRefreshInterval] = useState(3);
  const [volData, setVolData] = useState<VolatilityData | null>(null);

  const REFRESH_OPTIONS = [1, 2, 3, 5, 10];

  // Fetch analysis on interval
  const fetchData = useCallback(async () => {
    try {
      const [result, indicators] = await Promise.all([
        api.getOrderFlow(),
        api.getIndicators(),
      ]);
      setData(result);
      if (indicators?.volatility) setVolData(indicators.volatility);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const iv = setInterval(fetchData, refreshInterval * 1000);
    return () => clearInterval(iv);
  }, [fetchData, refreshInterval]);

  // Live trade stream via WebSocket
  useEffect(() => {
    return createPriceSocket((msg) => {
      if ((msg as unknown as { type: string }).type === "trade") {
        const t = msg as unknown as LiveTrade;
        tradesRef.current = [t, ...tradesRef.current].slice(0, 50);
        setLiveTrades([...tradesRef.current]);
      }
    });
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-muted text-sm">Connecting to order flow stream...</div>
      </div>
    );
  }

  const ready = data?.ready ?? false;
  const cls = data?.classifications;
  const totalVol = (cls?.whale.volume ?? 0) + (cls?.real.volume ?? 0) + (cls?.market_maker.volume ?? 0) + (cls?.bot.volume ?? 0);

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <h1 className="text-2xl font-bold">Order Flow Analysis</h1>
        <div className="flex items-center gap-3">
          {/* Refresh interval selector */}
          <div className="flex items-center gap-1">
            <span className="text-xs text-muted">Refresh:</span>
            {REFRESH_OPTIONS.map((s) => (
              <button
                key={s}
                onClick={() => setRefreshInterval(s)}
                className={`px-2 py-1 text-xs font-medium rounded transition-colors ${
                  refreshInterval === s
                    ? "bg-accent text-background"
                    : "bg-card text-muted hover:text-foreground border border-border"
                }`}
              >
                {s}s
              </button>
            ))}
          </div>
          {ready && (
            <div className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium ${
              data?.real_activity
                ? "bg-green/10 text-green border border-green/30"
                : "bg-red/10 text-red border border-red/30"
            }`}>
              <span className={`w-2 h-2 rounded-full ${data?.real_activity ? "bg-green animate-pulse" : "bg-red"}`} />
              {data?.real_activity ? "Real Activity Detected" : "Low Real Activity"}
            </div>
          )}
        </div>
      </div>
      <p className="text-muted text-sm mb-6">
        Live monitoring of order book, trades & market participants — updates every {refreshInterval}s
      </p>

      {!ready && (
        <div className="bg-card border border-border rounded-xl p-8 text-center text-muted">
          Collecting trade data... {data?.reason || "Please wait."}
        </div>
      )}

      {ready && data && (
        <>
          {/* Flow Score + Direction */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            <div className="bg-card border border-border rounded-xl p-4">
              <div className="text-xs text-muted mb-1">Flow Score</div>
              <div className="text-2xl font-bold">
                {data.flow_score}<span className="text-sm text-muted">/{data.flow_max_score}</span>
              </div>
              <div className="w-full h-2 bg-background rounded-full mt-2 overflow-hidden">
                <div
                  className="h-full rounded-full bg-accent"
                  style={{ width: `${((data.flow_score ?? 0) / (data.flow_max_score ?? 5)) * 100}%` }}
                />
              </div>
            </div>
            <div className="bg-card border border-border rounded-xl p-4">
              <div className="text-xs text-muted mb-1">Flow Direction</div>
              <div className={`text-2xl font-bold ${
                data.flow_direction === "BULLISH" ? "text-green" :
                data.flow_direction === "BEARISH" ? "text-red" : "text-muted"
              }`}>
                {data.flow_direction}
              </div>
            </div>
            <div className="bg-card border border-border rounded-xl p-4">
              <div className="text-xs text-muted mb-1">Volume Delta</div>
              <div className={`text-2xl font-bold font-mono ${(data.volume_delta_pct ?? 0) >= 0 ? "text-green" : "text-red"}`}>
                {(data.volume_delta_pct ?? 0) >= 0 ? "+" : ""}{fmt(data.volume_delta_pct)}%
              </div>
            </div>
            <div className="bg-card border border-border rounded-xl p-4">
              <div className="text-xs text-muted mb-1">Book Imbalance</div>
              <div className={`text-2xl font-bold font-mono ${(data.book_imbalance_pct ?? 0) >= 0 ? "text-green" : "text-red"}`}>
                {(data.book_imbalance_pct ?? 0) >= 0 ? "+" : ""}{fmt(data.book_imbalance_pct)}%
              </div>
            </div>
          </div>

          {/* Flow Reasons */}
          {data.flow_reasons && data.flow_reasons.length > 0 && (
            <div className="bg-card border border-border rounded-xl p-4 mb-6">
              <h2 className="text-sm font-semibold mb-2">Signals Triggered</h2>
              <div className="flex flex-wrap gap-2">
                {data.flow_reasons.map((r, i) => (
                  <span key={i} className="px-2 py-1 bg-accent/10 text-accent border border-accent/30 rounded text-xs">
                    {r}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Volatility Level */}
          {volData?.ready && (
            <div className="bg-card border border-border rounded-xl p-4 mb-6">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold">Volatility Level</h2>
                <span className={`px-3 py-1 rounded-lg text-xs font-bold border ${
                  volData.regime === "LOW" ? "bg-blue-500/10 text-blue-400 border-blue-500/30" :
                  volData.regime === "NORMAL" ? "bg-green/10 text-green border-green/30" :
                  volData.regime === "HIGH" ? "bg-yellow-500/10 text-yellow-400 border-yellow-500/30" :
                  volData.regime === "EXTREME" ? "bg-red/10 text-red border-red/30" :
                  "bg-muted/10 text-muted border-border"
                }`}>
                  {volData.regime}
                </span>
              </div>

              {/* Percentile gauge */}
              <div className="mb-4">
                <div className="flex justify-between text-xs text-muted mb-1">
                  <span>Low</span>
                  <span>Percentile: {fmt(volData.vol_percentile, 0)}th</span>
                  <span>High</span>
                </div>
                <div className="relative w-full h-3 bg-background rounded-full overflow-hidden">
                  {/* Quartile zones */}
                  <div className="absolute inset-0 flex">
                    <div className="h-full bg-blue-500/20" style={{ width: "25%" }} />
                    <div className="h-full bg-green/20" style={{ width: "25%" }} />
                    <div className="h-full bg-yellow-500/20" style={{ width: "25%" }} />
                    <div className="h-full bg-red/20" style={{ width: "25%" }} />
                  </div>
                  {/* Current position marker */}
                  <div
                    className="absolute top-0 h-full w-1 bg-foreground rounded-full"
                    style={{ left: `${Math.min(volData.vol_percentile, 100)}%` }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-muted mt-0.5">
                  <span>Q1: {fmt(volData.vol_q25, 3)}%</span>
                  <span>Q2: {fmt(volData.vol_q50, 3)}%</span>
                  <span>Q3: {fmt(volData.vol_q75, 3)}%</span>
                </div>
              </div>

              {/* Metrics grid */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <div>
                  <div className="text-xs text-muted">Recent Vol</div>
                  <div className="text-lg font-bold font-mono">{fmt(volData.vol_recent, 3)}%</div>
                </div>
                <div>
                  <div className="text-xs text-muted">Historical Vol</div>
                  <div className="text-lg font-bold font-mono">{fmt(volData.vol_candle, 3)}%</div>
                </div>
                <div>
                  <div className="text-xs text-muted">Vol Ratio</div>
                  <div className={`text-lg font-bold font-mono ${
                    volData.vol_ratio > 1.5 ? "text-red" : volData.vol_ratio < 0.5 ? "text-blue-400" : "text-foreground"
                  }`}>
                    {fmt(volData.vol_ratio, 2)}x
                  </div>
                </div>
                <div>
                  <div className="text-xs text-muted">ATR %</div>
                  <div className="text-lg font-bold font-mono">{fmt(volData.atr_pct, 3)}%</div>
                </div>
              </div>

              {/* Impact note */}
              <div className="mt-3 pt-3 border-t border-border text-xs text-muted">
                {volData.regime === "LOW" && "⚡ Low volatility — position size reduced to 80% (choppy markets)"}
                {volData.regime === "NORMAL" && "✅ Normal volatility — full position sizing active"}
                {volData.regime === "HIGH" && "⚠️ High volatility — position size reduced to 60%"}
                {volData.regime === "EXTREME" && "🛑 Extreme volatility — entries BLOCKED, position size capped at 30%"}
              </div>
            </div>
          )}

          {/* Market Participant Breakdown */}
          <div className="bg-card border border-border rounded-xl p-4 mb-6">
            <h2 className="text-sm font-semibold mb-3">Market Participants</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
              {cls && (
                <>
                  <ParticipantCard label="Whales" count={cls.whale.count} vol={cls.whale.volume} pct={cls.whale.pct} color="text-accent" />
                  <ParticipantCard label="Real Traders" count={cls.real.count} vol={cls.real.volume} pct={cls.real.pct} color="text-green" />
                  <ParticipantCard label="Market Makers" count={cls.market_maker.count} vol={cls.market_maker.volume} pct={cls.market_maker.pct} color="text-muted" />
                  <ParticipantCard label="Bots" count={cls.bot.count} vol={cls.bot.volume} pct={cls.bot.pct} color="text-red" />
                </>
              )}
            </div>
            {/* Volume bar */}
            {cls && totalVol > 0 && (
              <div className="flex rounded-full h-4 overflow-hidden">
                <div className="bg-accent" style={{ width: `${cls.whale.pct}%` }} title={`Whales: ${cls.whale.pct}%`} />
                <div className="bg-green" style={{ width: `${cls.real.pct}%` }} title={`Real: ${cls.real.pct}%`} />
                <div className="bg-muted/50" style={{ width: `${cls.market_maker.pct}%` }} title={`MM: ${cls.market_maker.pct}%`} />
                <div className="bg-red/60" style={{ width: `${cls.bot.pct}%` }} title={`Bots: ${cls.bot.pct}%`} />
              </div>
            )}
            <div className="flex items-center gap-4 text-[10px] text-muted mt-2">
              <span className="flex items-center gap-1"><span className="w-2 h-2 bg-accent inline-block rounded-sm" /> Whales</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 bg-green inline-block rounded-sm" /> Real</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 bg-muted/50 inline-block rounded-sm" /> Market Makers</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 bg-red/60 inline-block rounded-sm" /> Bots</span>
            </div>
          </div>

          {/* Buy vs Sell Pressure + Order Book */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
            {/* Buy/Sell Pressure */}
            <div className="bg-card border border-border rounded-xl p-4">
              <h2 className="text-sm font-semibold mb-3">Buy vs Sell Pressure</h2>
              <div className="space-y-3">
                <div>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="text-green">Taker Buy</span>
                    <span className="font-mono text-green">{fmt(data.taker_buy_vol, 2)} ETH ({data.taker_buy_count})</span>
                  </div>
                  <div className="w-full h-4 bg-background rounded-full overflow-hidden">
                    <div className="h-full bg-green rounded-full" style={{ width: `${data.buy_pressure ?? 50}%` }} />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="text-red">Taker Sell</span>
                    <span className="font-mono text-red">{fmt(data.taker_sell_vol, 2)} ETH ({data.taker_sell_count})</span>
                  </div>
                  <div className="w-full h-4 bg-background rounded-full overflow-hidden">
                    <div className="h-full bg-red rounded-full" style={{ width: `${100 - (data.buy_pressure ?? 50)}%` }} />
                  </div>
                </div>
                <div className="flex justify-between pt-2 border-t border-border">
                  <span className="text-sm text-muted">Net Delta</span>
                  <span className={`font-mono font-bold ${(data.volume_delta ?? 0) >= 0 ? "text-green" : "text-red"}`}>
                    {(data.volume_delta ?? 0) >= 0 ? "+" : ""}{fmt(data.volume_delta, 4)} ETH
                  </span>
                </div>
              </div>
            </div>

            {/* Order Book Depth */}
            <div className="bg-card border border-border rounded-xl p-4">
              <h2 className="text-sm font-semibold mb-3">Order Book Depth (Top 20)</h2>
              <div className="space-y-3">
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Bid Volume</span>
                  <span className="font-mono text-green text-sm">{fmt(data.book_bid_vol, 2)} ETH</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Ask Volume</span>
                  <span className="font-mono text-red text-sm">{fmt(data.book_ask_vol, 2)} ETH</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Best Bid / Ask</span>
                  <span className="font-mono text-sm">
                    <span className="text-green">${fmt(data.best_bid)}</span>
                    {" / "}
                    <span className="text-red">${fmt(data.best_ask)}</span>
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Spread</span>
                  <span className="font-mono text-sm">{fmt((data.book_spread_pct ?? 0), 4)}%</span>
                </div>
                {/* Walls */}
                {(data.bid_walls ?? []).length > 0 && (
                  <div className="pt-2 border-t border-border">
                    <span className="text-xs text-muted">Bid Walls:</span>
                    {data.bid_walls!.map((w, i) => (
                      <div key={i} className="flex justify-between text-xs mt-1">
                        <span className="text-green">${fmt(w.price)}</span>
                        <span className="font-mono">{fmt(w.qty, 2)} ETH (${fmt(w.value_usd, 0)})</span>
                      </div>
                    ))}
                  </div>
                )}
                {(data.ask_walls ?? []).length > 0 && (
                  <div className="pt-2 border-t border-border">
                    <span className="text-xs text-muted">Ask Walls:</span>
                    {data.ask_walls!.map((w, i) => (
                      <div key={i} className="flex justify-between text-xs mt-1">
                        <span className="text-red">${fmt(w.price)}</span>
                        <span className="font-mono">{fmt(w.qty, 2)} ETH (${fmt(w.value_usd, 0)})</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Activity + Whale Trades */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
            {/* Trading Pace */}
            <div className="bg-card border border-border rounded-xl p-4">
              <h2 className="text-sm font-semibold mb-3">Trading Activity</h2>
              <div className="space-y-3">
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Trades/sec (last 60s)</span>
                  <span className="font-mono text-sm">{fmt(data.trades_per_second)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Avg Trades/sec</span>
                  <span className="font-mono text-sm">{fmt(data.avg_trades_per_second)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Last 60s Volume</span>
                  <span className="font-mono text-sm">{fmt(data.last_60s_volume, 2)} ETH</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Burst Active</span>
                  <span className={`font-mono text-sm ${data.burst_active ? "text-accent" : "text-muted"}`}>
                    {data.burst_active ? "YES" : "NO"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Total Trades Analyzed</span>
                  <span className="font-mono text-sm">{data.trade_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-muted">Avg Trade Size</span>
                  <span className="font-mono text-sm">{fmt(data.avg_trade_size, 4)} ETH</span>
                </div>
              </div>
            </div>

            {/* Whale Trades */}
            <div className="bg-card border border-border rounded-xl p-4">
              <h2 className="text-sm font-semibold mb-3">
                Recent Whale Trades
                <span className="text-xs text-muted font-normal ml-2">(&gt; {fmt(data.whale_threshold, 4)} ETH)</span>
              </h2>
              {(!data.whale_trades || data.whale_trades.length === 0) ? (
                <div className="text-sm text-muted py-4 text-center">No whale trades detected</div>
              ) : (
                <div className="space-y-1 max-h-52 overflow-y-auto">
                  {data.whale_trades.map((t, i) => (
                    <div key={i} className="flex justify-between items-center text-xs py-1.5 border-b border-border last:border-0">
                      <span className={`font-medium ${t.side === "BUY" ? "text-green" : "text-red"}`}>
                        {t.side}
                      </span>
                      <span className="font-mono">{fmt(t.qty, 4)} ETH</span>
                      <span className="font-mono text-muted">${fmt(t.value_usd, 0)}</span>
                      <span className="text-muted">${fmt(t.price)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Live Trade Flow */}
          <div className="bg-card border border-border rounded-xl p-4">
            <h2 className="text-sm font-semibold mb-3">
              Live Trade Stream
              <span className="text-xs text-muted font-normal ml-2">(real-time via WebSocket)</span>
            </h2>
            {liveTrades.length === 0 ? (
              <div className="text-sm text-muted py-4 text-center">Waiting for trades...</div>
            ) : (
              <div className="space-y-0.5 max-h-64 overflow-y-auto font-mono text-xs">
                {liveTrades.map((t, i) => (
                  <div key={i} className={`flex justify-between py-1 px-2 rounded ${
                    t.side === "BUY" ? "bg-green/5" : "bg-red/5"
                  }`}>
                    <span className={`w-10 font-medium ${t.side === "BUY" ? "text-green" : "text-red"}`}>
                      {t.side}
                    </span>
                    <span>${fmt(t.price)}</span>
                    <span>{fmt(t.qty, 4)} ETH</span>
                    <span className="text-muted">${fmt(t.price * t.qty, 0)}</span>
                    <span className="text-muted">{new Date(t.time).toLocaleTimeString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function ParticipantCard({ label, count, vol, pct, color }: {
  label: string; count: number; vol: number; pct: number; color: string;
}) {
  return (
    <div className="text-center">
      <div className={`text-xl font-bold ${color}`}>{pct}%</div>
      <div className="text-xs text-muted mt-1">{label}</div>
      <div className="text-xs text-muted">{count} trades · {fmt(vol, 2)} ETH</div>
    </div>
  );
}
