"use client";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import { RefreshCw, Send, AlertCircle, Info, CheckCircle } from "lucide-react";
import type { TelegramEntry } from "@/lib/types";

function getLevelIcon(level: string) {
  if (level.includes("ERROR") || level.includes("CRITICAL"))
    return <AlertCircle className="w-4 h-4 text-red flex-shrink-0" />;
  if (level.includes("WARNING"))
    return <AlertCircle className="w-4 h-4 text-accent flex-shrink-0" />;
  if (level.includes("INFO"))
    return <CheckCircle className="w-4 h-4 text-green flex-shrink-0" />;
  return <Info className="w-4 h-4 text-muted flex-shrink-0" />;
}

export default function TelegramPage() {
  const fetcher = useCallback(() => api.getTelegramLog(100), []);
  const { data: logs, loading, countdown, refresh } = useAutoRefresh(fetcher, 15000);

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Send className="w-6 h-6 text-accent" />
          <h1 className="text-2xl font-bold">Telegram Log</h1>
        </div>
        <div className="flex items-center gap-3">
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
        ) : logs && logs.length > 0 ? (
          <div className="divide-y divide-border/50 max-h-[70vh] overflow-y-auto">
            {logs.map((entry: TelegramEntry, i: number) => (
              <div key={i} className="px-4 py-3 hover:bg-card-hover flex items-start gap-3">
                {getLevelIcon(entry.level)}
                <div className="flex-1 min-w-0">
                  <div className="text-sm break-words">{entry.message}</div>
                  <div className="flex items-center gap-2 mt-1">
                    <span className="text-xs text-muted">{entry.timestamp}</span>
                    <span
                      className={`text-xs px-1.5 py-0.5 rounded ${
                        entry.level.includes("ERROR")
                          ? "bg-red/20 text-red"
                          : entry.level.includes("WARNING")
                          ? "bg-accent/20 text-accent"
                          : "bg-green/20 text-green"
                      }`}
                    >
                      {entry.level}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="px-4 py-12 text-center text-muted">No telegram logs found</div>
        )}
      </div>

      <div className="mt-3 text-xs text-muted text-right">
        {logs ? `${logs.length} entries` : ""}
      </div>
    </div>
  );
}
