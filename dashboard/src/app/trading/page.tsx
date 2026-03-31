"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { api, createPriceSocket } from "@/lib/api";
import type { OHLCV, TickerData, Trade } from "@/lib/types";
import { useAutoRefresh } from "@/lib/hooks";

const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"] as const;

export default function TradingPage() {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<ReturnType<typeof import("lightweight-charts").createChart> | null>(null);
  const candleSeriesRef = useRef<unknown>(null);
  const [timeframe, setTimeframe] = useState<string>("1h");
  const [livePrice, setLivePrice] = useState<TickerData | null>(null);

  const tradesFetcher = useCallback(() => api.getTrades(20, "closed"), []);
  const { data: trades } = useAutoRefresh(tradesFetcher, 15000);

  // Load chart
  useEffect(() => {
    let cancelled = false;
    async function init() {
      const mod = await import("lightweight-charts");
      if (cancelled || !chartRef.current) return;

      if (chartInstance.current) {
        chartInstance.current.remove();
      }

      const chart = mod.createChart(chartRef.current, {
        width: chartRef.current.clientWidth,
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

        // Trade markers
        if (trades && trades.length > 0) {
          const markers = trades
            .filter((t: Trade) => t.entry_price)
            .map((t: Trade) => ({
              time: (new Date(t.timestamp).getTime() / 1000) as import("lightweight-charts").UTCTimestamp,
              position: t.side === "buy" ? ("belowBar" as const) : ("aboveBar" as const),
              color: t.side === "buy" ? "#0ecb81" : "#f6465d",
              shape: t.side === "buy" ? ("arrowUp" as const) : ("arrowDown" as const),
              text: `${t.side.toUpperCase()} $${t.entry_price.toFixed(2)}`,
            }))
            .sort((a: { time: number }, b: { time: number }) => (a.time as number) - (b.time as number));
          if (markers.length > 0) {
            candleSeries.setMarkers(markers);
          }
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
      } catch (e) {
        console.error("Chart data error:", e);
      }

      chart.timeScale().fitContent();

      const ro = new ResizeObserver(() => {
        if (chartRef.current) {
          chart.applyOptions({ width: chartRef.current.clientWidth });
        }
      });
      ro.observe(chartRef.current);
      return () => ro.disconnect();
    }
    init();
    return () => {
      cancelled = true;
    };
  }, [timeframe, trades]);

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
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        <div ref={chartRef} />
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
