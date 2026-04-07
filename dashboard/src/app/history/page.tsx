"use client";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import { Download, RefreshCw, Filter } from "lucide-react";
import type { Trade } from "@/lib/types";

export default function HistoryPage() {
  const [statusFilter, setStatusFilter] = useState<string>("");
  const fetcher = useCallback(() => api.getTrades(200, statusFilter || undefined), [statusFilter]);
  const { data: trades, loading, countdown, refresh } = useAutoRefresh(fetcher, 15000);

  function exportCSV() {
    if (!trades) return;
    const headers = "ID,Symbol,Side,Entry,Exit,Size,PnL,Status,Time\n";
    const rows = trades
      .map(
        (t: Trade) =>
          `${t.id},${t.symbol ?? "ETHUSDT"},${t.side ?? t.trade_type ?? ""},${t.entry_price},${t.exit_price ?? ""},${t.size},${t.pnl ?? ""},${t.status},${t.timestamp}`
      )
      .join("\n");
    const blob = new Blob([headers + rows], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `trades_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">Trade History</h1>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 bg-card border border-border rounded-lg px-3 py-1.5">
            <Filter className="w-4 h-4 text-muted" />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="bg-transparent text-sm text-foreground outline-none"
            >
              <option value="">All</option>
              <option value="open">Open</option>
              <option value="closed">Closed</option>
            </select>
          </div>
          <button
            onClick={exportCSV}
            className="flex items-center gap-2 px-3 py-1.5 bg-accent text-background text-sm font-medium rounded-lg hover:bg-accent-hover transition-colors"
          >
            <Download className="w-4 h-4" /> Export CSV
          </button>
          <span className="text-xs text-muted">{countdown}s</span>
          <button onClick={refresh} className="p-2 rounded-lg bg-card hover:bg-card-hover border border-border">
            <RefreshCw className="w-4 h-4 text-muted" />
          </button>
        </div>
      </div>

      <div className="bg-card border border-border rounded-xl overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center h-40">
            <RefreshCw className="w-5 h-5 text-accent animate-spin" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-muted text-left text-xs uppercase">
                  <th className="px-4 py-3">ID</th>
                  <th className="px-4 py-3">Symbol</th>
                  <th className="px-4 py-3">Side</th>
                  <th className="px-4 py-3">Entry</th>
                  <th className="px-4 py-3">Exit</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">P&L</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Time</th>
                </tr>
              </thead>
              <tbody>
                {trades && trades.length > 0 ? (
                  trades.map((t: Trade) => (
                    <tr key={t.id} className="border-b border-border/50 hover:bg-card-hover">
                      <td className="px-4 py-3 font-mono">{t.id}</td>
                      <td className="px-4 py-3">{t.symbol ?? "ETHUSDT"}</td>
                      <td className={`px-4 py-3 font-medium ${(t.side ?? t.trade_type) === "buy" ? "text-green" : "text-red"}`}>
                        {(t.side ?? t.trade_type ?? "—").toUpperCase()}
                      </td>
                      <td className="px-4 py-3 font-mono">${t.entry_price.toFixed(2)}</td>
                      <td className="px-4 py-3 font-mono">
                        {t.exit_price ? `$${t.exit_price.toFixed(2)}` : "—"}
                      </td>
                      <td className="px-4 py-3 font-mono">{t.size.toFixed(4)}</td>
                      <td
                        className={`px-4 py-3 font-mono font-medium ${
                          (t.pnl ?? 0) >= 0 ? "text-green" : "text-red"
                        }`}
                      >
                        {t.pnl != null ? `${t.pnl >= 0 ? "+" : ""}$${t.pnl.toFixed(2)}` : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`px-2 py-0.5 rounded text-xs ${
                            t.status === "open"
                              ? "bg-accent/20 text-accent"
                              : "bg-muted/20 text-muted"
                          }`}
                        >
                          {t.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-muted text-xs">
                        {new Date(t.timestamp).toLocaleString()}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={9} className="px-4 py-8 text-center text-muted">
                      No trades found
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="mt-3 text-xs text-muted text-right">
        {trades ? `${trades.length} trades` : ""}
      </div>
    </div>
  );
}
