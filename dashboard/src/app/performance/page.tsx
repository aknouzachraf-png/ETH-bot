"use client";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import { RefreshCw, TrendingUp, TrendingDown, Target, BarChart3, Award, Scale } from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
} from "recharts";

export default function PerformancePage() {
  const fetcher = useCallback(() => api.getPerformance(), []);
  const { data, loading, countdown, refresh } = useAutoRefresh(fetcher, 30000);

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center h-96">
        <RefreshCw className="w-6 h-6 text-accent animate-spin" />
      </div>
    );
  }

  const statCards = [
    { label: "Total Trades", value: data.total_trades.toString(), icon: BarChart3, color: "text-foreground" },
    { label: "Win Rate", value: `${data.win_rate.toFixed(1)}%`, icon: Target, color: "text-accent" },
    { label: "Wins", value: data.wins.toString(), icon: TrendingUp, color: "text-green" },
    { label: "Losses", value: data.losses.toString(), icon: TrendingDown, color: "text-red" },
    { label: "Profit Factor", value: data.profit_factor.toFixed(2), icon: Scale, color: "text-accent" },
    { label: "Total P&L", value: `${data.total_pnl >= 0 ? "+" : ""}$${data.total_pnl.toFixed(2)}`, icon: Award, color: data.total_pnl >= 0 ? "text-green" : "text-red" },
    { label: "Avg Win", value: `+$${data.avg_win.toFixed(2)}`, icon: TrendingUp, color: "text-green" },
    { label: "Avg Loss", value: `$${data.avg_loss.toFixed(2)}`, icon: TrendingDown, color: "text-red" },
  ];

  // Build P&L per trade for bar chart
  const pnlBars = data.trades.map((t, i) => ({
    trade: i + 1,
    pnl: t.pnl ?? 0,
  }));

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">Performance Analytics</h1>
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted">{countdown}s</span>
          <button onClick={refresh} className="p-2 rounded-lg bg-card hover:bg-card-hover border border-border">
            <RefreshCw className="w-4 h-4 text-muted" />
          </button>
        </div>
      </div>

      {/* Stat cards grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {statCards.map((s) => (
          <div key={s.label} className="bg-card border border-border rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-muted">{s.label}</span>
              <s.icon className={`w-4 h-4 ${s.color}`} />
            </div>
            <div className={`text-xl font-bold font-mono ${s.color}`}>{s.value}</div>
          </div>
        ))}
      </div>

      {/* Equity Curve */}
      <div className="bg-card border border-border rounded-xl p-5 mb-6">
        <h2 className="text-sm font-medium text-muted mb-4">Equity Curve</h2>
        {data.equity_curve.length > 0 ? (
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={data.equity_curve}>
              <CartesianGrid stroke="#2b3139" strokeDasharray="3 3" />
              <XAxis
                dataKey="timestamp"
                tick={{ fill: "#848e9c", fontSize: 10 }}
                tickFormatter={(v: string) => new Date(v).toLocaleDateString()}
              />
              <YAxis tick={{ fill: "#848e9c", fontSize: 10 }} domain={["auto", "auto"]} />
              <Tooltip
                contentStyle={{ backgroundColor: "#1e2329", border: "1px solid #2b3139", borderRadius: 8 }}
                labelStyle={{ color: "#848e9c" }}
                formatter={(v: number) => [`$${v.toFixed(2)}`, "Balance"]}
              />
              <Line type="monotone" dataKey="balance" stroke="#f0b90b" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="text-center text-muted py-12">No data yet</div>
        )}
      </div>

      {/* P&L per Trade */}
      <div className="bg-card border border-border rounded-xl p-5">
        <h2 className="text-sm font-medium text-muted mb-4">P&L per Trade</h2>
        {pnlBars.length > 0 ? (
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={pnlBars}>
              <CartesianGrid stroke="#2b3139" strokeDasharray="3 3" />
              <XAxis dataKey="trade" tick={{ fill: "#848e9c", fontSize: 10 }} />
              <YAxis tick={{ fill: "#848e9c", fontSize: 10 }} />
              <Tooltip
                contentStyle={{ backgroundColor: "#1e2329", border: "1px solid #2b3139", borderRadius: 8 }}
                formatter={(v: number) => [`$${v.toFixed(2)}`, "P&L"]}
              />
              <Bar dataKey="pnl">
                {pnlBars.map((entry, i) => (
                  <Cell key={i} fill={entry.pnl >= 0 ? "#0ecb81" : "#f6465d"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="text-center text-muted py-12">No trades yet</div>
        )}
      </div>
    </div>
  );
}
