"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import type { BacktestResult } from "@/lib/types";

const TIMEFRAMES = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M"];
const PERIOD_OPTIONS = [
  { label: "30 days", value: 30 },
  { label: "90 days", value: 90 },
  { label: "180 days", value: 180 },
  { label: "1 year", value: 365 },
  { label: "2 years", value: 730 },
];

export default function BacktestPage() {
  const [timeframe, setTimeframe] = useState("1h");
  const [days, setDays] = useState(90);
  const [slPct, setSlPct] = useState(3);
  const [tpPct, setTpPct] = useState(6);
  const [posPct, setPosPct] = useState(50);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runBacktest = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const r = await api.runBacktest({
        timeframe,
        days,
        stop_loss_pct: slPct,
        take_profit_pct: tpPct,
        position_size_pct: posPct,
      });
      if (r.error) {
        setError(r.error);
      } else {
        setResult(r);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Backtest failed");
    } finally {
      setLoading(false);
    }
  };

  const s = result?.stats;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold mb-1">Backtesting</h1>
        <p className="text-muted text-sm">Test your strategy on historical data before risking real money</p>
      </div>

      {/* Config Panel */}
      <div className="bg-card border border-border rounded-xl p-5">
        <h2 className="text-sm font-semibold text-muted mb-4 uppercase tracking-wider">Configuration</h2>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {/* Timeframe */}
          <div>
            <label className="block text-xs text-muted mb-1">Timeframe</label>
            <select
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value)}
              className="w-full bg-background border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
            >
              {TIMEFRAMES.map((tf) => (
                <option key={tf} value={tf}>{tf}</option>
              ))}
            </select>
          </div>

          {/* Period */}
          <div>
            <label className="block text-xs text-muted mb-1">Period</label>
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="w-full bg-background border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
            >
              {PERIOD_OPTIONS.map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </div>

          {/* Stop Loss */}
          <div>
            <label className="block text-xs text-muted mb-1">Stop Loss %</label>
            <input
              type="number"
              value={slPct}
              onChange={(e) => setSlPct(Number(e.target.value))}
              min={0.5}
              max={20}
              step={0.5}
              className="w-full bg-background border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
            />
          </div>

          {/* Take Profit */}
          <div>
            <label className="block text-xs text-muted mb-1">Take Profit %</label>
            <input
              type="number"
              value={tpPct}
              onChange={(e) => setTpPct(Number(e.target.value))}
              min={0.5}
              max={50}
              step={0.5}
              className="w-full bg-background border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
            />
          </div>

          {/* Position Size */}
          <div>
            <label className="block text-xs text-muted mb-1">Position Size %</label>
            <input
              type="number"
              value={posPct}
              onChange={(e) => setPosPct(Number(e.target.value))}
              min={5}
              max={100}
              step={5}
              className="w-full bg-background border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
            />
          </div>
        </div>

        <button
          onClick={runBacktest}
          disabled={loading}
          className="mt-4 px-6 py-2.5 bg-accent text-background font-semibold rounded-lg hover:opacity-90 transition-opacity disabled:opacity-50"
        >
          {loading ? "Running Backtest..." : "Run Backtest"}
        </button>
      </div>

      {error && (
        <div className="bg-red/10 border border-red/30 rounded-xl p-4 text-red text-sm">{error}</div>
      )}

      {loading && (
        <div className="bg-card border border-border rounded-xl p-12 text-center">
          <div className="animate-spin w-8 h-8 border-2 border-accent border-t-transparent rounded-full mx-auto mb-3" />
          <p className="text-muted text-sm">Fetching {days} days of data and running strategy...</p>
        </div>
      )}

      {s && result && (
        <>
          {/* Stats Overview */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard
              label="Total Return"
              value={`${s.total_return_pct >= 0 ? "+" : ""}${s.total_return_pct}%`}
              color={s.total_return_pct >= 0 ? "text-green" : "text-red"}
              sub={`$${s.initial_balance.toLocaleString()} → $${s.final_balance.toLocaleString()}`}
            />
            <StatCard
              label="Win Rate"
              value={`${s.win_rate}%`}
              color={s.win_rate >= 50 ? "text-green" : "text-red"}
              sub={`${s.wins}W / ${s.losses}L of ${s.total_trades} trades`}
            />
            <StatCard
              label="Profit Factor"
              value={s.profit_factor.toFixed(2)}
              color={s.profit_factor >= 1.5 ? "text-green" : s.profit_factor >= 1 ? "text-yellow" : "text-red"}
              sub={`Avg Win: $${s.avg_win} | Avg Loss: $${s.avg_loss}`}
            />
            <StatCard
              label="Max Drawdown"
              value={`-${s.max_drawdown_pct}%`}
              color={s.max_drawdown_pct < 10 ? "text-green" : s.max_drawdown_pct < 20 ? "text-yellow" : "text-red"}
              sub={`Sharpe: ${s.sharpe_ratio} | Avg Hold: ${s.avg_duration_hours}h`}
            />
          </div>

          {/* PnL Breakdown */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <MiniStat label="Total PnL" value={`$${s.total_pnl.toLocaleString()}`} color={s.total_pnl >= 0 ? "text-green" : "text-red"} />
            <MiniStat label="Best Trade" value={`$${s.best_trade.toLocaleString()}`} color="text-green" />
            <MiniStat label="Worst Trade" value={`$${s.worst_trade.toLocaleString()}`} color="text-red" />
            <MiniStat label="Sharpe Ratio" value={s.sharpe_ratio.toFixed(2)} color={s.sharpe_ratio > 1 ? "text-green" : "text-muted"} />
          </div>

          {/* Equity Curve */}
          <div className="bg-card border border-border rounded-xl p-5">
            <h2 className="text-sm font-semibold text-muted mb-3 uppercase tracking-wider">Equity Curve</h2>
            <div className="h-64 flex items-end gap-px">
              {(() => {
                const curve = result.equity_curve;
                const min = Math.min(...curve.map((e) => e.balance));
                const max = Math.max(...curve.map((e) => e.balance));
                const range = max - min || 1;
                const step = Math.max(1, Math.floor(curve.length / 200));
                const sampled = curve.filter((_, i) => i % step === 0 || i === curve.length - 1);
                return sampled.map((e, i) => {
                  const pct = ((e.balance - min) / range) * 100;
                  const isProfit = e.balance >= s.initial_balance;
                  return (
                    <div
                      key={i}
                      className={`flex-1 rounded-t ${isProfit ? "bg-green/70" : "bg-red/70"}`}
                      style={{ height: `${Math.max(pct, 2)}%` }}
                      title={`$${e.balance.toLocaleString()}`}
                    />
                  );
                });
              })()}
            </div>
            <div className="flex justify-between text-xs text-muted mt-2">
              <span>${Math.min(...result.equity_curve.map((e) => e.balance)).toLocaleString()}</span>
              <span>${Math.max(...result.equity_curve.map((e) => e.balance)).toLocaleString()}</span>
            </div>
          </div>

          {/* Trade List */}
          <div className="bg-card border border-border rounded-xl p-5">
            <h2 className="text-sm font-semibold text-muted mb-3 uppercase tracking-wider">
              Trade History ({result.trades.length} trades)
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-muted text-xs border-b border-border">
                    <th className="pb-2 text-left">#</th>
                    <th className="pb-2 text-left">Entry</th>
                    <th className="pb-2 text-left">Exit</th>
                    <th className="pb-2 text-right">Entry $</th>
                    <th className="pb-2 text-right">Exit $</th>
                    <th className="pb-2 text-right">PnL</th>
                    <th className="pb-2 text-right">PnL %</th>
                    <th className="pb-2 text-left">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {result.trades.map((t, i) => (
                    <tr key={i} className="border-b border-border/50 hover:bg-background/50">
                      <td className="py-2 text-muted">{i + 1}</td>
                      <td className="py-2 text-xs">{new Date(t.entry_time).toLocaleDateString()}</td>
                      <td className="py-2 text-xs">{new Date(t.exit_time).toLocaleDateString()}</td>
                      <td className="py-2 text-right font-mono">${t.entry_price.toFixed(2)}</td>
                      <td className="py-2 text-right font-mono">${t.exit_price.toFixed(2)}</td>
                      <td className={`py-2 text-right font-mono font-medium ${t.pnl >= 0 ? "text-green" : "text-red"}`}>
                        {t.pnl >= 0 ? "+" : ""}${t.pnl.toFixed(2)}
                      </td>
                      <td className={`py-2 text-right font-mono ${t.pnl_pct >= 0 ? "text-green" : "text-red"}`}>
                        {t.pnl_pct >= 0 ? "+" : ""}{t.pnl_pct.toFixed(2)}%
                      </td>
                      <td className="py-2 text-xs text-muted">{t.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function StatCard({ label, value, color, sub }: { label: string; value: string; color: string; sub: string }) {
  return (
    <div className="bg-card border border-border rounded-xl p-4">
      <div className="text-xs text-muted mb-1">{label}</div>
      <div className={`text-2xl font-bold font-mono ${color}`}>{value}</div>
      <div className="text-xs text-muted mt-1">{sub}</div>
    </div>
  );
}

function MiniStat({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="bg-card border border-border rounded-xl p-3">
      <div className="text-xs text-muted">{label}</div>
      <div className={`text-lg font-bold font-mono ${color}`}>{value}</div>
    </div>
  );
}
