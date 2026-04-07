"use client";
import { useEffect, useState, useRef } from "react";
import { api } from "@/lib/api";
import type { QuantAnalysis } from "@/lib/types";

function fmt(n: number | null | undefined, decimals = 2): string {
  if (n == null) return "N/A";
  return n.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function pctColor(v: number): string {
  return v >= 0 ? "text-green" : "text-red";
}

export default function DataPage() {
  const [data, setData] = useState<QuantAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<ReturnType<
    typeof import("lightweight-charts").createChart
  > | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const result = await api.getQuantAnalysis();
        if (!cancelled) setData(result);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Failed to load");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => { cancelled = true; };
  }, []);

  // Render 2-year price chart
  useEffect(() => {
    if (!data || !chartRef.current) return;
    let cancelled = false;
    let chart: ReturnType<typeof import("lightweight-charts").createChart> | null = null;
    let ro: ResizeObserver | null = null;

    async function render() {
      const mod = await import("lightweight-charts");
      if (cancelled || !chartRef.current) return;

      if (chartInstance.current) {
        chartInstance.current.remove();
        chartInstance.current = null;
      }

      let retries = 0;
      while (chartRef.current.clientWidth === 0 && retries < 20) {
        await new Promise((r) => setTimeout(r, 50));
        retries++;
      }
      if (cancelled || !chartRef.current) return;

      chart = mod.createChart(chartRef.current, {
        width: chartRef.current.clientWidth || 800,
        height: 350,
        layout: {
          background: { type: mod.ColorType.Solid, color: "#1e2329" },
          textColor: "#848e9c",
        },
        grid: {
          vertLines: { color: "#2b3139" },
          horzLines: { color: "#2b3139" },
        },
        rightPriceScale: { borderColor: "#2b3139" },
        timeScale: { borderColor: "#2b3139", timeVisible: false },
      });
      chartInstance.current = chart;

      const lineSeries = chart.addLineSeries({
        color: "#f0b90b",
        lineWidth: 2,
        title: "ETH/USDT",
      });

      const chartData = data!.price_history.map((p) => ({
        time: (p.time / 1000) as import("lightweight-charts").UTCTimestamp,
        value: p.price,
      }));
      lineSeries.setData(chartData);

      // SMA lines
      if (data!.averages.sma_50 != null) {
        const sma50Line = chart.addLineSeries({
          color: "#7b61ff",
          lineWidth: 1,
          lineStyle: 2,
          title: "SMA 50",
        });
        const last50 = chartData.slice(-50);
        if (last50.length > 0) {
          const avg50 = data!.averages.sma_50;
          sma50Line.setData([
            { time: last50[0].time, value: avg50 },
            { time: last50[last50.length - 1].time, value: avg50 },
          ]);
        }
      }

      if (data!.averages.sma_200 != null) {
        const sma200Line = chart.addLineSeries({
          color: "#0ecb81",
          lineWidth: 1,
          lineStyle: 2,
          title: "SMA 200",
        });
        const last200 = chartData.slice(-200);
        if (last200.length > 0) {
          const avg200 = data!.averages.sma_200;
          sma200Line.setData([
            { time: last200[0].time, value: avg200 },
            { time: last200[last200.length - 1].time, value: avg200 },
          ]);
        }
      }

      chart.timeScale().fitContent();

      ro = new ResizeObserver(() => {
        if (chartRef.current && chart) {
          chart.applyOptions({ width: chartRef.current.clientWidth });
        }
      });
      ro.observe(chartRef.current);
    }

    render();
    return () => {
      cancelled = true;
      if (ro) ro.disconnect();
      if (chart) {
        chart.remove();
        chartInstance.current = null;
      }
    };
  }, [data]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-muted text-lg">Loading 2-year data & running Monte Carlo simulation...</div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-red text-lg">{error || "Failed to load data"}</div>
      </div>
    );
  }

  const pred = data.prediction_30d;
  const risk = data.risk;
  const stats = data.statistics;
  const maxBar = Math.max(...data.distribution.map((d) => d.count));

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Data & Average</h1>
      <p className="text-muted text-sm mb-6">
        {data.data_points} days of ETH/USDT data · Quantitative analysis with Monte Carlo simulation (10,000 paths)
      </p>

      {/* Current Price + key stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <div className="bg-card border border-border rounded-xl p-4">
          <div className="text-xs text-muted mb-1">Current Price</div>
          <div className="text-xl font-bold font-mono">${fmt(data.current_price)}</div>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <div className="text-xs text-muted mb-1">All-Time High</div>
          <div className="text-xl font-bold font-mono text-green">${fmt(stats.all_time_high)}</div>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <div className="text-xs text-muted mb-1">All-Time Low</div>
          <div className="text-xl font-bold font-mono text-red">${fmt(stats.all_time_low)}</div>
        </div>
        <div className="bg-card border border-border rounded-xl p-4">
          <div className="text-xs text-muted mb-1">Max Drawdown</div>
          <div className="text-xl font-bold font-mono text-red">{fmt(stats.max_drawdown * 100)}%</div>
        </div>
      </div>

      {/* 2-Year Chart */}
      <div className="bg-card border border-border rounded-xl overflow-hidden mb-6">
        <div className="px-4 py-3 border-b border-border">
          <h2 className="text-sm font-semibold">ETH/USDT — 2 Year Price History</h2>
        </div>
        <div ref={chartRef} style={{ minHeight: 350 }} />
      </div>

      {/* Moving Averages */}
      <div className="bg-card border border-border rounded-xl p-4 mb-6">
        <h2 className="text-sm font-semibold mb-3">Moving Averages</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {(["sma_20", "sma_50", "sma_100", "sma_200", "ema_20", "ema_50", "ema_100", "ema_200"] as const).map(
            (key) => {
              const val = data.averages[key];
              const isAbove = val != null && data.current_price > val;
              return (
                <div key={key} className="flex justify-between items-center py-2 border-b border-border last:border-0">
                  <span className="text-xs text-muted uppercase">{key.replace("_", " ")}</span>
                  <span className={`font-mono text-sm ${isAbove ? "text-green" : "text-red"}`}>
                    ${fmt(val)}
                  </span>
                </div>
              );
            }
          )}
        </div>
        <div className="mt-3 text-xs text-muted">
          <span className="text-green">Green</span> = price above average,{" "}
          <span className="text-red">Red</span> = price below average
        </div>
      </div>

      {/* 30-Day Prediction */}
      <div className="bg-card border border-border rounded-xl p-4 mb-6">
        <h2 className="text-sm font-semibold mb-3">
          30-Day Price Prediction{" "}
          <span className="text-xs text-muted font-normal">(Geometric Brownian Motion)</span>
        </h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
          <div>
            <div className="text-xs text-muted">Predicted Mean</div>
            <div className={`text-lg font-bold font-mono ${pctColor(pred.expected_change_pct)}`}>
              ${fmt(pred.mean)}
            </div>
            <div className={`text-xs ${pctColor(pred.expected_change_pct)}`}>
              {pred.expected_change_pct >= 0 ? "+" : ""}{fmt(pred.expected_change_pct)}%
            </div>
          </div>
          <div>
            <div className="text-xs text-muted">Predicted Median</div>
            <div className="text-lg font-bold font-mono">${fmt(pred.median)}</div>
          </div>
          <div>
            <div className="text-xs text-muted">Best Case (95th)</div>
            <div className="text-lg font-bold font-mono text-green">${fmt(pred.percentiles.p95)}</div>
          </div>
          <div>
            <div className="text-xs text-muted">Worst Case (5th)</div>
            <div className="text-lg font-bold font-mono text-red">${fmt(pred.percentiles.p5)}</div>
          </div>
        </div>

        {/* Percentile range bar */}
        <div className="text-xs text-muted mb-2">Price range (5th – 95th percentile)</div>
        <div className="relative h-8 bg-background rounded-lg overflow-hidden border border-border">
          {(() => {
            const low = pred.percentiles.p5;
            const high = pred.percentiles.p95;
            const range = high - low;
            const currentPos = ((data.current_price - low) / range) * 100;
            const meanPos = ((pred.mean - low) / range) * 100;
            return (
              <>
                <div
                  className="absolute top-0 bottom-0 bg-accent/20"
                  style={{ left: "10%", right: "10%" }}
                />
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-muted"
                  style={{ left: `${Math.min(100, Math.max(0, currentPos))}%` }}
                  title={`Current: $${fmt(data.current_price)}`}
                />
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-accent"
                  style={{ left: `${Math.min(100, Math.max(0, meanPos))}%` }}
                  title={`Predicted: $${fmt(pred.mean)}`}
                />
                <div className="absolute left-1 top-1/2 -translate-y-1/2 text-[10px] text-red font-mono">
                  ${fmt(low, 0)}
                </div>
                <div className="absolute right-1 top-1/2 -translate-y-1/2 text-[10px] text-green font-mono">
                  ${fmt(high, 0)}
                </div>
              </>
            );
          })()}
        </div>
        <div className="flex justify-between text-[10px] text-muted mt-1">
          <span>■ Gray = Current price</span>
          <span>■ Gold = Predicted mean</span>
        </div>
      </div>

      {/* Risk Analysis */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        <div className="bg-card border border-border rounded-xl p-4">
          <h2 className="text-sm font-semibold mb-3">
            Risk Analysis{" "}
            <span className="text-xs text-muted font-normal">(Value at Risk)</span>
          </h2>
          <div className="space-y-3">
            <div className="flex justify-between">
              <span className="text-sm text-muted">VaR 95% (30d)</span>
              <span className="font-mono text-red text-sm">{fmt(risk.var_95_pct)}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">VaR 99% (30d)</span>
              <span className="font-mono text-red text-sm">{fmt(risk.var_99_pct)}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">CVaR / Expected Shortfall 95%</span>
              <span className="font-mono text-red text-sm">{fmt(risk.cvar_95_pct)}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">Highest Risk Price (5th pctile)</span>
              <span className="font-mono text-red text-sm">${fmt(risk.highest_risk_price)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">Lowest Risk Price (95th pctile)</span>
              <span className="font-mono text-green text-sm">${fmt(risk.lowest_risk_price)}</span>
            </div>
            <hr className="border-border" />
            <div className="text-xs text-muted">
              VaR 95% = there is a 95% chance your max loss will not exceed {fmt(Math.abs(risk.var_95_pct))}%
              over 30 days (${fmt(Math.abs(risk.var_95_pct / 100) * data.current_price)} per ETH).
            </div>
          </div>
        </div>

        <div className="bg-card border border-border rounded-xl p-4">
          <h2 className="text-sm font-semibold mb-3">Probability & Statistics</h2>
          <div className="space-y-3">
            <div>
              <div className="flex justify-between mb-1">
                <span className="text-sm text-muted">Probability Price Goes Up</span>
                <span className="font-mono text-green text-sm">{fmt(risk.prob_up, 1)}%</span>
              </div>
              <div className="w-full h-3 bg-background rounded-full overflow-hidden">
                <div
                  className="h-full bg-green rounded-full"
                  style={{ width: `${risk.prob_up}%` }}
                />
              </div>
            </div>
            <div>
              <div className="flex justify-between mb-1">
                <span className="text-sm text-muted">Probability Price Goes Down</span>
                <span className="font-mono text-red text-sm">{fmt(risk.prob_down, 1)}%</span>
              </div>
              <div className="w-full h-3 bg-background rounded-full overflow-hidden">
                <div
                  className="h-full bg-red rounded-full"
                  style={{ width: `${risk.prob_down}%` }}
                />
              </div>
            </div>
            <hr className="border-border" />
            <div className="flex justify-between">
              <span className="text-sm text-muted">Daily Volatility</span>
              <span className="font-mono text-sm">{fmt(stats.daily_volatility * 100, 3)}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">Annual Volatility</span>
              <span className="font-mono text-sm">{fmt(stats.annual_volatility * 100)}%</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">Sharpe Ratio</span>
              <span className={`font-mono text-sm ${stats.sharpe_ratio >= 0 ? "text-green" : "text-red"}`}>
                {fmt(stats.sharpe_ratio, 3)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-muted">Avg Daily Return</span>
              <span className={`font-mono text-sm ${pctColor(stats.daily_return_mean)}`}>
                {fmt(stats.daily_return_mean * 100, 4)}%
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Distribution histogram */}
      <div className="bg-card border border-border rounded-xl p-4 mb-6">
        <h2 className="text-sm font-semibold mb-1">
          30-Day Price Distribution{" "}
          <span className="text-xs text-muted font-normal">(10,000 Monte Carlo paths)</span>
        </h2>
        <p className="text-xs text-muted mb-3">Simulated distribution of ETH price in 30 days</p>
        <div className="flex items-end gap-px" style={{ height: 160 }}>
          {data.distribution.map((bin, i) => {
            const h = maxBar > 0 ? (bin.count / maxBar) * 100 : 0;
            const isLeft = bin.price < data.current_price;
            return (
              <div
                key={i}
                className="flex-1 rounded-t-sm transition-all hover:opacity-80"
                style={{
                  height: `${h}%`,
                  backgroundColor: isLeft ? "rgba(246,70,93,0.5)" : "rgba(14,203,129,0.5)",
                  minWidth: 2,
                }}
                title={`$${fmt(bin.price, 0)}: ${bin.count} simulations`}
              />
            );
          })}
        </div>
        <div className="flex justify-between text-[10px] text-muted mt-1">
          <span>${fmt(data.distribution[0]?.price, 0)}</span>
          <span className="text-accent">Current: ${fmt(data.current_price, 0)}</span>
          <span>${fmt(data.distribution[data.distribution.length - 1]?.price, 0)}</span>
        </div>
        <div className="flex items-center gap-4 text-[10px] text-muted mt-2">
          <span className="flex items-center gap-1">
            <span className="w-3 h-2 bg-red/50 inline-block rounded-sm" /> Below current
          </span>
          <span className="flex items-center gap-1">
            <span className="w-3 h-2 bg-green/50 inline-block rounded-sm" /> Above current
          </span>
        </div>
      </div>

      {/* Method explanation */}
      <div className="bg-card border border-border rounded-xl p-4">
        <h2 className="text-sm font-semibold mb-2">Methodology</h2>
        <div className="text-xs text-muted space-y-1">
          <p>
            <strong>Data:</strong> {data.data_points} daily candles from{" "}
            {new Date(data.date_range.start).toLocaleDateString()} to{" "}
            {new Date(data.date_range.end).toLocaleDateString()}
          </p>
          <p>
            <strong>Model:</strong> Geometric Brownian Motion (GBM) — the standard quant model for
            asset price simulation. S(t) = S₀ · exp((μ - σ²/2)·t + σ·W(t))
          </p>
          <p>
            <strong>Simulation:</strong> 10,000 Monte Carlo paths over 30 days using calibrated
            drift (μ) and volatility (σ) from historical daily log returns.
          </p>
          <p>
            <strong>Risk:</strong> Value at Risk (VaR) and Conditional VaR (CVaR / Expected Shortfall)
            computed from the simulated return distribution.
          </p>
        </div>
      </div>
    </div>
  );
}
