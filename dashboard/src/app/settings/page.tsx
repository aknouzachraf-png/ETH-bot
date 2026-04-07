"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/hooks";
import type { Trade } from "@/lib/types";
import {
  RefreshCw,
  Settings as SettingsIcon,
  Play,
  Square,
  ShoppingCart,
  ArrowUpCircle,
  ArrowDownCircle,
  Save,
  Bot,
  AlertCircle,
  CheckCircle,
  XCircle,
} from "lucide-react";

export default function SettingsPage() {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const settingsFetcher = useCallback(() => api.getSettings(), []);
  const botFetcher = useCallback(() => api.getBotStatus(), []);
  const positionsFetcher = useCallback(() => api.getPositions(), []);
  const { data: settings, refresh: refreshSettings } = useAutoRefresh(settingsFetcher, 30000);
  const { data: botStatus, refresh: refreshBot } = useAutoRefresh(botFetcher, 5000);
  const { data: positions, refresh: refreshPositions } = useAutoRefresh(positionsFetcher, 5000);

  const isRunning = mounted ? !!botStatus?.running : false;

  const [stopLoss, setStopLoss] = useState<string>("");
  const [takeProfit, setTakeProfit] = useState<string>("");
  const [posSize, setPosSize] = useState<string>("");
  const [dailyLoss, setDailyLoss] = useState<string>("");
  const [timeframe, setTimeframe] = useState<string>("");
  const [capital, setCapital] = useState<string>("");

  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  function showMessage(type: "success" | "error", text: string) {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  }

  async function handleBotStart() {
    setActionLoading("start");
    try {
      await api.startBot();
      showMessage("success", "Bot started");
      refreshBot();
    } catch (e: unknown) {
      showMessage("error", e instanceof Error ? e.message : "Failed to start bot");
    }
    setActionLoading(null);
  }

  async function handleBotStop() {
    setActionLoading("stop");
    try {
      await api.stopBot();
      showMessage("success", "Bot stopped");
      refreshBot();
    } catch (e: unknown) {
      showMessage("error", e instanceof Error ? e.message : "Failed to stop bot");
    }
    setActionLoading(null);
  }

  async function handleManualOrder(side: string) {
    setActionLoading(side);
    try {
      const result = await api.manualOrder(side);
      showMessage("success", `${side.toUpperCase()} order executed at $${(result as Record<string, number>).price?.toFixed(2) || "?"}`);
      refreshPositions();
    } catch (e: unknown) {
      showMessage("error", e instanceof Error ? e.message : "Order failed");
    }
    setActionLoading(null);
  }

  async function handleClosePosition(tradeId: number) {
    setActionLoading(`close-${tradeId}`);
    try {
      const result = await api.closePosition(tradeId) as Record<string, number>;
      showMessage(
        "success",
        `Position #${tradeId} closed at $${result.exit_price?.toFixed(2) || "?"} | PnL: $${result.pnl?.toFixed(2) || "?"}`
      );
      refreshPositions();
    } catch (e: unknown) {
      showMessage("error", e instanceof Error ? e.message : "Failed to close position");
    }
    setActionLoading(null);
  }

  async function handleSaveSettings() {
    setActionLoading("save");
    try {
      const update: Record<string, number | string> = {};
      if (stopLoss) update.stop_loss_percent = parseFloat(stopLoss);
      if (takeProfit) update.take_profit_percent = parseFloat(takeProfit);
      if (posSize) update.position_size_percent = parseFloat(posSize);
      if (dailyLoss) update.daily_loss_limit_percent = parseFloat(dailyLoss);
      if (timeframe) update.timeframe = timeframe;
      if (capital) update.initial_balance = parseFloat(capital);
      if (Object.keys(update).length === 0) {
        showMessage("error", "No changes to save");
        setActionLoading(null);
        return;
      }
      await api.updateSettings(update);
      showMessage("success", "Settings updated");
      refreshSettings();
    } catch (e: unknown) {
      showMessage("error", e instanceof Error ? e.message : "Failed to update");
    }
    setActionLoading(null);
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <SettingsIcon className="w-6 h-6 text-accent" />
          <h1 className="text-2xl font-bold">Settings & Controls</h1>
        </div>
      </div>

      {/* Toast message */}
      {message && (
        <div
          className={`fixed top-4 right-4 z-50 px-5 py-3 rounded-lg border flex items-center gap-3 shadow-lg animate-[fadeIn_0.2s_ease-out] ${
            message.type === "success"
              ? "bg-card border-green/50"
              : "bg-card border-red/50"
          }`}
        >
          {message.type === "success" ? (
            <CheckCircle className="w-5 h-5 text-green" />
          ) : (
            <AlertCircle className="w-5 h-5 text-red" />
          )}
          <span className={`text-sm font-medium ${message.type === "success" ? "text-green" : "text-red"}`}>
            {message.text}
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Bot Controls */}
        <div className="bg-card border border-border rounded-xl p-5">
          <div className="flex items-center gap-2 mb-4">
            <Bot className="w-5 h-5 text-accent" />
            <h2 className="text-lg font-semibold">Bot Controls</h2>
          </div>

          <div className="flex items-center gap-3 mb-6">
            <div
              className={`w-3 h-3 rounded-full ${
                isRunning ? "bg-green animate-pulse-green" : "bg-red"
              }`}
            />
            <span className={`font-medium ${isRunning ? "text-green" : "text-red"}`}>
              {isRunning ? `Running (PID ${botStatus?.pid})` : "Stopped"}
            </span>
          </div>

          <div className="flex gap-3">
            <button
              onClick={handleBotStart}
              disabled={isRunning || actionLoading === "start"}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-3 bg-green/20 text-green border border-green/30 rounded-lg hover:bg-green/30 disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-medium"
            >
              {actionLoading === "start" ? (
                <RefreshCw className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-4 h-4" />
              )}
              Start Bot
            </button>
            <button
              onClick={handleBotStop}
              disabled={!isRunning || actionLoading === "stop"}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-3 bg-red/20 text-red border border-red/30 rounded-lg hover:bg-red/30 disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-medium"
            >
              {actionLoading === "stop" ? (
                <RefreshCw className="w-4 h-4 animate-spin" />
              ) : (
                <Square className="w-4 h-4" />
              )}
              Stop Bot
            </button>
          </div>
        </div>

        {/* Manual Trading */}
        <div className="bg-card border border-border rounded-xl p-5">
          <div className="flex items-center gap-2 mb-4">
            <ShoppingCart className="w-5 h-5 text-accent" />
            <h2 className="text-lg font-semibold">Manual Trading</h2>
          </div>
          <p className="text-sm text-muted mb-4">
            Execute manual market orders on ETH/USDT with current position size settings.
          </p>
          <div className="flex gap-3">
            <button
              onClick={() => handleManualOrder("buy")}
              disabled={actionLoading === "buy"}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-3 bg-green text-background rounded-lg hover:bg-green/80 disabled:opacity-50 transition-colors font-bold text-lg"
            >
              {actionLoading === "buy" ? (
                <RefreshCw className="w-5 h-5 animate-spin" />
              ) : (
                <ArrowUpCircle className="w-5 h-5" />
              )}
              BUY
            </button>
            <button
              onClick={() => handleManualOrder("sell")}
              disabled={actionLoading === "sell"}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-3 bg-red text-white rounded-lg hover:bg-red/80 disabled:opacity-50 transition-colors font-bold text-lg"
            >
              {actionLoading === "sell" ? (
                <RefreshCw className="w-5 h-5 animate-spin" />
              ) : (
                <ArrowDownCircle className="w-5 h-5" />
              )}
              SELL
            </button>
          </div>
        </div>

        {/* Open Positions */}
        <div className="bg-card border border-border rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-5 h-5 text-accent" />
              <h2 className="text-lg font-semibold">Open Positions</h2>
            </div>
            <button onClick={refreshPositions} className="p-1.5 rounded-lg bg-background hover:bg-card-hover border border-border">
              <RefreshCw className="w-3.5 h-3.5 text-muted" />
            </button>
          </div>
          {positions && positions.length > 0 ? (
            <div className="space-y-3">
              {positions.map((t: Trade) => (
                <div key={t.id} className="flex items-center justify-between bg-background border border-border rounded-lg p-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-xs font-medium px-2 py-0.5 rounded bg-green/20 text-green">
                        {(t.side ?? t.trade_type ?? "BUY").toUpperCase()}
                      </span>
                      <span className="text-sm font-mono font-medium">{t.symbol ?? "ETHUSDT"}</span>
                      <span className="text-xs text-muted">#{t.id}</span>
                    </div>
                    <div className="flex gap-4 text-xs text-muted">
                      <span>Entry: <span className="text-foreground font-mono">${t.entry_price.toFixed(2)}</span></span>
                      <span>Size: <span className="text-foreground font-mono">{t.size.toFixed(4)}</span></span>
                      <span>SL: <span className="text-foreground font-mono">${t.stop_loss?.toFixed(2) ?? "—"}</span></span>
                      <span>TP: <span className="text-foreground font-mono">${t.take_profit?.toFixed(2) ?? "—"}</span></span>
                    </div>
                  </div>
                  <button
                    onClick={() => handleClosePosition(t.id)}
                    disabled={actionLoading === `close-${t.id}`}
                    className="flex items-center gap-1.5 px-3 py-2 bg-red text-white rounded-lg hover:bg-red/80 disabled:opacity-50 transition-colors text-sm font-medium"
                  >
                    {actionLoading === `close-${t.id}` ? (
                      <RefreshCw className="w-4 h-4 animate-spin" />
                    ) : (
                      <XCircle className="w-4 h-4" />
                    )}
                    Close
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted text-center py-4">No open positions</p>
          )}
        </div>

        {/* Current Settings */}
        <div className="bg-card border border-border rounded-xl p-5">
          <h2 className="text-lg font-semibold mb-4">Current Settings</h2>
          {settings ? (
            <div className="space-y-3">
              {[
                { label: "Symbol", value: settings.trading_symbol },
                { label: "Timeframe", value: settings.timeframe },
                { label: "Stop Loss", value: `${settings.stop_loss_percent.toFixed(1)}%` },
                { label: "Take Profit", value: `${settings.take_profit_percent.toFixed(1)}%` },
                { label: "Position Size", value: `${settings.position_size_percent.toFixed(1)}%` },
                { label: "Daily Loss Limit", value: `${settings.daily_loss_limit_percent.toFixed(1)}%` },
                { label: "Initial Balance", value: `$${settings.initial_balance.toFixed(2)}` },
                { label: "MA Short", value: settings.ma_short.toString() },
                { label: "MA Long", value: settings.ma_long.toString() },
                { label: "Mode", value: settings.demo_mode ? "Demo" : settings.testnet ? "Testnet" : "Live" },
              ].map((s) => (
                <div key={s.label} className="flex items-center justify-between">
                  <span className="text-sm text-muted">{s.label}</span>
                  <span className="text-sm font-mono font-medium">{s.value}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex items-center justify-center h-32">
              <RefreshCw className="w-5 h-5 text-accent animate-spin" />
            </div>
          )}
        </div>

        {/* Edit Settings */}
        <div className="bg-card border border-border rounded-xl p-5">
          <h2 className="text-lg font-semibold mb-4">Edit Parameters</h2>
          <div className="space-y-4">
            {/* Timeframe selector */}
            <div>
              <label className="text-sm text-muted block mb-1">Bot Timeframe</label>
              <select
                value={timeframe}
                onChange={(e) => setTimeframe(e.target.value)}
                className="w-full px-3 py-2 bg-background border border-border rounded-lg text-foreground font-mono text-sm outline-none focus:border-accent transition-colors"
              >
                <option value="">{settings?.timeframe ?? "Select..."}</option>
                {["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M"].map((tf) => (
                  <option key={tf} value={tf}>{tf}</option>
                ))}
              </select>
            </div>

            {/* Capital */}
            <div>
              <label className="text-sm text-muted block mb-1">Initial Capital ($)</label>
              <input
                type="number"
                step="100"
                value={capital}
                onChange={(e) => setCapital(e.target.value)}
                placeholder={settings?.initial_balance?.toFixed(0) || "10000"}
                className="w-full px-3 py-2 bg-background border border-border rounded-lg text-foreground font-mono text-sm outline-none focus:border-accent transition-colors"
              />
            </div>

            {[
              { label: "Stop Loss %", value: stopLoss, setter: setStopLoss, placeholder: settings?.stop_loss_percent.toFixed(1) },
              { label: "Take Profit %", value: takeProfit, setter: setTakeProfit, placeholder: settings?.take_profit_percent.toFixed(1) },
              { label: "Position Size %", value: posSize, setter: setPosSize, placeholder: settings?.position_size_percent.toFixed(1) },
              { label: "Daily Loss Limit %", value: dailyLoss, setter: setDailyLoss, placeholder: settings?.daily_loss_limit_percent.toFixed(1) },
            ].map((field) => (
              <div key={field.label}>
                <label className="text-sm text-muted block mb-1">{field.label}</label>
                <input
                  type="number"
                  step="0.1"
                  value={field.value}
                  onChange={(e) => field.setter(e.target.value)}
                  placeholder={field.placeholder || ""}
                  className="w-full px-3 py-2 bg-background border border-border rounded-lg text-foreground font-mono text-sm outline-none focus:border-accent transition-colors"
                />
              </div>
            ))}
            <button
              onClick={handleSaveSettings}
              disabled={actionLoading === "save"}
              className="w-full flex items-center justify-center gap-2 px-4 py-3 bg-accent text-background rounded-lg hover:bg-accent-hover disabled:opacity-50 transition-colors font-medium"
            >
              {actionLoading === "save" ? (
                <RefreshCw className="w-4 h-4 animate-spin" />
              ) : (
                <Save className="w-4 h-4" />
              )}
              Save Changes
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
