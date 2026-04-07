"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { api, createPriceSocket } from "@/lib/api";
import type { OHLCV, TickerData, Trade } from "@/lib/types";
import { useAutoRefresh } from "@/lib/hooks";

const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"] as const;

export default function TradingPage() {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<ReturnType<typeof import("lightweight-charts").createChart> | null>(null);
  const candleSeriesRef = useRef<ReturnType<ReturnType<typeof import("lightweight-charts").createChart>["addCandlestickSeries"]> | null>(null);
  const [timeframe, setTimeframe] = useState<string>("1h");
  const [livePrice, setLivePrice] = useState<TickerData | null>(null);
  const [chartLoading, setChartLoading] = useState(true);
  const [chartError, setChartError] = useState<string | null>(null);

  const tradesFetcher = useCallback(() => api.getTrades(20, "closed"), []);
  const { data: trades } = useAutoRefresh(tradesFetcher, 15000);

  // Load chart — only depends on timeframe, NOT trades
  useEffect(() => {
    let cancelled = false;
    let chart: ReturnType<typeof import("lightweight-charts").createChart> | null = null;
    let ro: ResizeObserver | null = null;

    setChartLoading(true);
    setChartError(null);

    async function init() {
      const mod = await import("lightweight-charts");
      if (cancelled || !chartRef.current) return;

      // Wait for the container to have width (layout ready)
      let retries = 0;
      while (chartRef.current.clientWidth === 0 && retries < 20) {
        await new Promise((r) => setTimeout(r, 50));
        retries++;
      }
      if (cancelled || !chartRef.current) return;

      if (chartInstance.current) {
        chartInstance.current.remove();
        chartInstance.current = null;
        candleSeriesRef.current = null;
      }

      const width = chartRef.current.clientWidth || 800;

      chart = mod.createChart(chartRef.current, {
        width,
        height: 500,
        layout: {
          background: { type: mod.ColorType.Solid, color: "#1e2329" },
          textColor: "#848e9c",
        },
        grid: {
          vertLines: { color: "#2b3139" },
          horzLines: { color: "#2b3139" },
        },
        crosshair: { mode: mod.CrosshairMode.Normal },
        rightPriceScale: { borderColor: "#2b3139" },
        timeScale: {
          borderColor: "#2b3139",
          timeVisible: true,
          secondsVisible: false,
        },
      });
      chartInstance.current = chart;

      if (cancelled) return;

      const candleSeries = chart.addCandlestickSeries({
        upColor: "#0ecb81",
        downColor: "#f6465d",
        borderDownColor: "#f6465d",
        borderUpColor: "#0ecb81",
        wickDownColor: "#f6465d",
        wickUpColor: "#0ecb81",
      });
      candleSeriesRef.current = candleSeries;

      // Fetch OHLCV data
      try {
        const ohlcv = await api.getOHLCV("ETHUSDT", timeframe, 200);
        if (cancelled || !chart) return;

        const chartData = ohlcv.map((c: OHLCV) => ({
          time: (c.time / 1000) as import("lightweight-charts").UTCTimestamp,
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        }));
        candleSeries.setData(chartData);

        // MA20 line
        if (ohlcv.length >= 20) {
          const ma20Series = chart.addLineSeries({
            color: "#f0b90b",
            lineWidth: 1,
            title: "MA20",
          });
          const ma20Data = [];
          for (let i = 19; i < ohlcv.length; i++) {
            const slice = ohlcv.slice(i - 19, i + 1);
            const avg = slice.reduce((s: number, c: OHLCV) => s + c.close, 0) / 20;
            ma20Data.push({
              time: (ohlcv[i].time / 1000) as import("lightweight-charts").UTCTimestamp,
              value: avg,
            });
          }
          ma20Series.setData(ma20Data);
        }

        // MA50 line
        if (ohlcv.length >= 50) {
          const ma50Series = chart.addLineSeries({
            color: "#7b61ff",
            lineWidth: 1,
            title: "MA50",
          });
          const ma50Data = [];
          for (let i = 49; i < ohlcv.length; i++) {
            const slice = ohlcv.slice(i - 49, i + 1);
            const avg = slice.reduce((s: number, c: OHLCV) => s + c.close, 0) / 50;
            ma50Data.push({
              time: (ohlcv[i].time / 1000) as import("lightweight-charts").UTCTimestamp,
              value: avg,
            });
          }
          ma50Series.setData(ma50Data);
        }

        // Volume
        const volumeSeries = chart.addHistogramSeries({
          color: "#26a69a",
          priceFormat: { type: "volume" },
          priceScaleId: "",
        });
        chart.priceScale("").applyOptions({
          scaleMargins: { top: 0.8, bottom: 0 },
        });
        volumeSeries.setData(
          ohlcv.map((c: OHLCV) => ({
            time: (c.time / 1000) as import("lightweight-charts").UTCTimestamp,
            value: c.volume,
            color: c.close >= c.open ? "rgba(14,203,129,0.3)" : "rgba(246,70,93,0.3)",
          }))
        );

        if (!cancelled && chart) chart.timeScale().fitContent();
        setChartLoading(false);
      } catch (e) {
        console.error("Chart data error:", e);
        setChartError("Failed to load chart data");
        setChartLoading(false);
      }

      if (cancelled || !chart || !chartRef.current) return;

      ro = new ResizeObserver(() => {
        if (chartRef.current && chart) {
          chart.applyOptions({ width: chartRef.current.clientWidth });
        }
      });
      ro.observe(chartRef.current);
    }
    init();
    return () => {
      cancelled = true;
      if (ro) ro.disconnect();
      if (chart) {
        chart.remove();
        chartInstance.current = null;
        candleSeriesRef.current = null;
      }
    };
  }, [timeframe]);

  // Update trade markers separately — no chart recreation
  useEffect(() => {
    const cs = candleSeriesRef.current;
    if (!cs || !trades || trades.length === 0) return;

    const markers = trades
      .filter((t: Trade) => t.entry_price && (t.side || t.trade_type))
      .map((t: Trade) => {
        const side = t.side || t.trade_type || "";
        return {
          time: (new Date(t.timestamp).getTime() / 1000) as import("lightweight-charts").UTCTimestamp,
          position: side === "buy" ? ("belowBar" as const) : ("aboveBar" as const),
          color: side === "buy" ? "#0ecb81" : "#f6465d",
          shape: side === "buy" ? ("arrowUp" as const) : ("arrowDown" as const),
          text: `${side.toUpperCase()} $${t.entry_price.toFixed(2)}`,
        };
      })
      .sort((a: { time: number }, b: { time: number }) => (a.time as number) - (b.time as number));

    if (markers.length > 0) {
      cs.setMarkers(markers);
    }
  }, [trades]);

  // Live price WebSocket
  useEffect(() => {
    return createPriceSocket((data: TickerData) => {
      if (data.symbol === "ETHUSDT") setLivePrice(data);
    });
  }, []);

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <div>
          <h1 className="text-2xl font-bold">Live Trading</h1>
          {livePrice && (
            <div className="flex items-baseline gap-3 mt-1">
              <span className="text-xl font-mono font-bold">
                ${livePrice.price.toFixed(2)}
              </span>
              <span
                className={`text-sm ${
                  livePrice.change >= 0 ? "text-green" : "text-red"
                }`}
              >
                {livePrice.change >= 0 ? "+" : ""}
                {livePrice.change.toFixed(2)}%
              </span>
              <span className="text-xs text-muted">
                H: ${livePrice.high.toFixed(2)} · L: ${livePrice.low.toFixed(2)} · Vol: {(livePrice.volume / 1e6).toFixed(1)}M
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Timeframe tabs */}
      <div className="flex gap-1 mb-4">
        {TIMEFRAMES.map((tf) => (
          <button
            key={tf}
            onClick={() => setTimeframe(tf)}
            className={`px-3 py-1.5 text-xs font-medium rounded transition-colors ${
              timeframe === tf
                ? "bg-accent text-background"
                : "bg-card text-muted hover:text-foreground hover:bg-card-hover border border-border"
            }`}
          >
            {tf}
          </button>
        ))}
      </div>

      {/* Chart */}
      <div className="bg-card border border-border rounded-xl overflow-hidden relative" style={{ minHeight: 500 }}>
        {chartLoading && (
          <div className="absolute inset-0 flex items-center justify-center z-10 bg-card">
            <div className="text-muted text-sm">Loading chart...</div>
          </div>
        )}
        {chartError && (
          <div className="absolute inset-0 flex items-center justify-center z-10 bg-card">
            <div className="text-red text-sm">{chartError}</div>
          </div>
        )}
        <div ref={chartRef} style={{ minHeight: 500 }} />
      </div>

      {/* Legend */}
      <div className="flex items-center gap-6 mt-3 text-xs text-muted">
        <span className="flex items-center gap-1">
          <span className="w-3 h-0.5 bg-[#f0b90b] inline-block" /> MA20
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-0.5 bg-[#7b61ff] inline-block" /> MA50
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 bg-green inline-block rotate-45" /> Buy
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 bg-red inline-block rotate-45" /> Sell
        </span>
      </div>
    </div>
  );
}
