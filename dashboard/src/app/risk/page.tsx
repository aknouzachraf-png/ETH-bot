"use client";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import { RefreshCw, ShieldAlert, ShieldCheck, AlertTriangle } from "lucide-react";

export default function RiskPage() {
  const fetcher = useCallback(() => api.getRisk(), []);
  const heatmapFetcher = useCallback(() => api.getHeatmap(), []);
  const { data, loading, countdown, refresh } = useAutoRefresh(fetcher, 15000);
  const { data: heatmap } = useAutoRefresh(heatmapFetcher, 60000);

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center h-96">
        <RefreshCw className="w-6 h-6 text-accent animate-spin" />
      </div>
    );
  }

  const riskPercent = Math.min(data.risk_usage, 100);

  // Heatmap grid
  const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const hours = Array.from({ length: 24 }, (_, i) => i);

  function getHeatColor(val: number): string {
    if (val === 0) return "#2b3139";
    if (val > 0) {
      const intensity = Math.min(val / 50, 1);
      return `rgba(14,203,129,${0.2 + intensity * 0.6})`;
    }
    const intensity = Math.min(Math.abs(val) / 50, 1);
    return `rgba(246,70,93,${0.2 + intensity * 0.6})`;
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">Risk Management</h1>
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted">{countdown}s</span>
          <button onClick={refresh} className="p-2 rounded-lg bg-card hover:bg-card-hover border border-border">
            <RefreshCw className="w-4 h-4 text-muted" />
          </button>
        </div>
      </div>

      {/* Risk status */}
      <div
        className={`mb-6 px-4 py-3 rounded-lg border flex items-center gap-3 ${
          data.can_trade
            ? "bg-green/10 border-green/30"
            : "bg-red/10 border-red/30"
        }`}
      >
        {data.can_trade ? (
          <ShieldCheck className="w-5 h-5 text-green" />
        ) : (
          <AlertTriangle className="w-5 h-5 text-red" />
        )}
        <span className={`text-sm font-medium ${data.can_trade ? "text-green" : "text-red"}`}>
          {data.can_trade ? "Trading Allowed" : "Daily Loss Limit Reached – Trading Paused"}
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {/* Daily Loss Gauge */}
        <div className="bg-card border border-border rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm text-muted">Daily Risk Usage</span>
            <ShieldAlert className="w-4 h-4 text-muted" />
          </div>
          <div className="flex items-end gap-2 mb-3">
            <span className="text-3xl font-bold font-mono">{riskPercent.toFixed(1)}%</span>
            <span className="text-sm text-muted mb-1">of limit</span>
          </div>
          <div className="w-full h-3 bg-background rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${riskPercent}%`,
                backgroundColor:
                  riskPercent < 50 ? "#0ecb81" : riskPercent < 80 ? "#f0b90b" : "#f6465d",
              }}
            />
          </div>
          <div className="flex justify-between text-xs text-muted mt-2">
            <span>Loss: ${Math.abs(data.daily_loss).toFixed(2)}</span>
            <span>Limit: ${data.daily_limit.toFixed(2)}</span>
          </div>
        </div>

        {/* Risk Parameters */}
        <div className="bg-card border border-border rounded-xl p-5">
          <h3 className="text-sm text-muted mb-4">Risk Parameters</h3>
          <div className="space-y-3">
            {[
              { label: "Stop Loss", value: `${data.stop_loss_percent.toFixed(1)}%` },
              { label: "Take Profit", value: `${data.take_profit_percent.toFixed(1)}%` },
              { label: "Position Size", value: `${data.position_size_percent.toFixed(1)}%` },
              { label: "Daily Loss Limit", value: `${data.daily_loss_limit_percent.toFixed(1)}%` },
              { label: "Balance", value: `$${data.balance.toFixed(2)}` },
            ].map((p) => (
              <div key={p.label} className="flex items-center justify-between">
                <span className="text-sm text-muted">{p.label}</span>
                <span className="text-sm font-mono font-medium">{p.value}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* P&L Heatmap */}
      <div className="bg-card border border-border rounded-xl p-5">
        <h2 className="text-sm font-medium text-muted mb-4">P&L Heatmap (Day × Hour)</h2>
        {heatmap && Object.keys(heatmap).length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr>
                  <th className="text-left py-1 px-2 text-muted">Day</th>
                  {hours.map((h) => (
                    <th key={h} className="text-center py-1 px-0.5 text-muted w-8">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {days.map((day) => (
                  <tr key={day}>
                    <td className="py-1 px-2 text-muted font-medium">{day.slice(0, 3)}</td>
                    {hours.map((h) => {
                      const val = heatmap[`${day}-${h}`] || 0;
                      return (
                        <td key={h} className="py-1 px-0.5">
                          <div
                            className="w-full h-6 rounded-sm flex items-center justify-center text-[9px] font-mono"
                            style={{ backgroundColor: getHeatColor(val) }}
                            title={`${day} ${h}:00 — $${val.toFixed(2)}`}
                          >
                            {val !== 0 ? (val > 0 ? "+" : "") + val.toFixed(0) : ""}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center text-muted py-12">No heatmap data yet</div>
        )}
      </div>
    </div>
  );
}
