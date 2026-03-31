"use client";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import {
  Wallet,
  TrendingUp,
  TrendingDown,
  Activity,
  BarChart3,
  Target,
  Clock,
  RefreshCw,
} from "lucide-react";

export default function OverviewPage() {
  const fetcher = useCallback(() => api.getOverview(), []);
  const { data, loading, countdown, refresh } = useAutoRefresh(fetcher, 10000);

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center h-96">
        <RefreshCw className="w-6 h-6 text-accent animate-spin" />
      </div>
    );
  }

  const cards = [
    {
      label: "Balance",
      value: `$${data.balance.toFixed(2)}`,
      icon: Wallet,
      color: "text-accent",
    },
    {
      label: "Daily P&L",
      value: `${data.daily_pnl >= 0 ? "+" : ""}$${data.daily_pnl.toFixed(2)}`,
      icon: data.daily_pnl >= 0 ? TrendingUp : TrendingDown,
      color: data.daily_pnl >= 0 ? "text-green" : "text-red",
    },
    {
      label: "Total P&L",
      value: `${data.total_pnl >= 0 ? "+" : ""}$${data.total_pnl.toFixed(2)}`,
      icon: BarChart3,
      color: data.total_pnl >= 0 ? "text-green" : "text-red",
    },
    {
      label: "Win Rate",
      value: `${data.win_rate.toFixed(1)}%`,
      icon: Target,
      color: "text-accent",
    },
    {
      label: "Total Trades",
      value: data.total_trades.toString(),
      icon: Activity,
      color: "text-foreground",
    },
    {
      label: "Today's Trades",
      value: data.today_trades.toString(),
      icon: Clock,
      color: "text-foreground",
    },
  ];

  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold">Dashboard Overview</h1>
          <p className="text-sm text-muted mt-1">
            Binance Demo Mode · ETH/USDT
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted">Refresh in {countdown}s</span>
          <button
            onClick={refresh}
            className="p-2 rounded-lg bg-card hover:bg-card-hover border border-border transition-colors"
          >
            <RefreshCw className="w-4 h-4 text-muted" />
          </button>
        </div>
      </div>

      {/* Status banner */}
      <div
        className={`mb-6 px-4 py-3 rounded-lg border flex items-center gap-3 ${
          data.bot_running
            ? "bg-green/10 border-green/30"
            : "bg-red/10 border-red/30"
        }`}
      >
        <div
          className={`w-2.5 h-2.5 rounded-full ${
            data.bot_running ? "bg-green animate-pulse-green" : "bg-red"
          }`}
        />
        <span className={`text-sm font-medium ${data.bot_running ? "text-green" : "text-red"}`}>
          Bot is {data.bot_running ? "running" : "stopped"}
        </span>
        {data.position_open && (
          <span className="ml-auto text-xs bg-accent/20 text-accent px-2 py-1 rounded">
            Position Open
          </span>
        )}
      </div>

      {/* Cards grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map((card) => (
          <div
            key={card.label}
            className="bg-card border border-border rounded-xl p-5 hover:bg-card-hover transition-colors"
          >
            <div className="flex items-center justify-between mb-3">
              <span className="text-sm text-muted">{card.label}</span>
              <card.icon className={`w-5 h-5 ${card.color}`} />
            </div>
            <div className={`text-2xl font-bold font-mono ${card.color}`}>
              {card.value}
            </div>
          </div>
        ))}
      </div>

      {/* Last update */}
      {data.last_update && (
        <div className="mt-6 text-xs text-muted text-right">
          Last update: {new Date(data.last_update).toLocaleString()}
        </div>
      )}
    </div>
  );
}
