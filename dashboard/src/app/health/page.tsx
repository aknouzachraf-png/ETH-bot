"use client";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import {
  RefreshCw,
  HeartPulse,
  Wifi,
  WifiOff,
  Database,
  Bot,
  AlertCircle,
  Gauge,
} from "lucide-react";

export default function HealthPage() {
  const fetcher = useCallback(() => api.getHealth(), []);
  const { data, loading, countdown, refresh } = useAutoRefresh(fetcher, 10000);

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center h-96">
        <RefreshCw className="w-6 h-6 text-accent animate-spin" />
      </div>
    );
  }

  const checks = [
    {
      label: "Binance API",
      ok: data.api_connected,
      icon: data.api_connected ? Wifi : WifiOff,
      detail: `${data.api_latency_ms.toFixed(0)}ms latency`,
    },
    {
      label: "Database",
      ok: data.database_connected,
      icon: Database,
      detail: data.database_connected ? "Connected" : "Disconnected",
    },
    {
      label: "Trading Bot",
      ok: data.bot_running,
      icon: Bot,
      detail: data.bot_running ? `PID ${data.bot_pid}` : "Not running",
    },
  ];

  const allOk = checks.every((c) => c.ok);

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <HeartPulse className="w-6 h-6 text-accent" />
          <h1 className="text-2xl font-bold">System Health</h1>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted">{countdown}s</span>
          <button onClick={refresh} className="p-2 rounded-lg bg-card hover:bg-card-hover border border-border">
            <RefreshCw className="w-4 h-4 text-muted" />
          </button>
        </div>
      </div>

      {/* Overall status */}
      <div
        className={`mb-6 px-4 py-4 rounded-lg border flex items-center gap-3 ${
          allOk ? "bg-green/10 border-green/30" : "bg-red/10 border-red/30"
        }`}
      >
        <HeartPulse className={`w-6 h-6 ${allOk ? "text-green" : "text-red"}`} />
        <div>
          <div className={`font-medium ${allOk ? "text-green" : "text-red"}`}>
            {allOk ? "All Systems Operational" : "Issues Detected"}
          </div>
          <div className="text-xs text-muted mt-0.5">
            Last checked: {new Date(data.uptime).toLocaleTimeString()}
          </div>
        </div>
      </div>

      {/* Health checks */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        {checks.map((c) => (
          <div key={c.label} className="bg-card border border-border rounded-xl p-5">
            <div className="flex items-center justify-between mb-3">
              <c.icon className={`w-5 h-5 ${c.ok ? "text-green" : "text-red"}`} />
              <div
                className={`w-3 h-3 rounded-full ${
                  c.ok ? "bg-green animate-pulse-green" : "bg-red"
                }`}
              />
            </div>
            <div className="text-sm font-medium">{c.label}</div>
            <div className="text-xs text-muted mt-1">{c.detail}</div>
          </div>
        ))}
      </div>

      {/* API Latency */}
      <div className="bg-card border border-border rounded-xl p-5 mb-6">
        <div className="flex items-center gap-2 mb-3">
          <Gauge className="w-4 h-4 text-muted" />
          <span className="text-sm text-muted">API Latency</span>
        </div>
        <div className="flex items-end gap-2">
          <span className="text-3xl font-bold font-mono">
            {data.api_latency_ms.toFixed(0)}
          </span>
          <span className="text-muted mb-1">ms</span>
        </div>
        <div className="w-full h-2 bg-background rounded-full mt-3 overflow-hidden">
          <div
            className="h-full rounded-full transition-all"
            style={{
              width: `${Math.min(data.api_latency_ms / 10, 100)}%`,
              backgroundColor:
                data.api_latency_ms < 200
                  ? "#0ecb81"
                  : data.api_latency_ms < 500
                  ? "#f0b90b"
                  : "#f6465d",
            }}
          />
        </div>
      </div>

      {/* Recent Errors */}
      <div className="bg-card border border-border rounded-xl p-5">
        <div className="flex items-center gap-2 mb-3">
          <AlertCircle className="w-4 h-4 text-red" />
          <span className="text-sm text-muted">Recent Errors ({data.recent_errors.length})</span>
        </div>
        {data.recent_errors.length > 0 ? (
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {data.recent_errors.map((err, i) => (
              <div key={i} className="text-xs font-mono text-red/80 bg-red/5 rounded p-2 break-all">
                {err}
              </div>
            ))}
          </div>
        ) : (
          <div className="text-sm text-green">No errors</div>
        )}
      </div>
    </div>
  );
}
