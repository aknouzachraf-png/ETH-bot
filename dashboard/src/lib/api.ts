const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";

async function fetchAPI<T>(path: string, options?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(API_KEY ? { "x-api-key": API_KEY } : {}),
    ...(options?.headers as Record<string, string>),
  };
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const text = await res.text().catch(() => "Unknown error");
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json();
}

export const api = {
  getOverview: () => fetchAPI<import("./types").Overview>("/api/overview"),
  getTrades: (limit = 100, status?: string) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (status) params.set("status", status);
    return fetchAPI<import("./types").Trade[]>(`/api/trades?${params}`);
  },
  getPerformance: () => fetchAPI<import("./types").Performance>("/api/performance"),
  getOHLCV: (symbol = "ETHUSDT", timeframe = "1h", limit = 100) =>
    fetchAPI<import("./types").OHLCV[]>(
      `/api/ohlcv?symbol=${symbol}&timeframe=${timeframe}&limit=${limit}`
    ),
  getRisk: () => fetchAPI<import("./types").Risk>("/api/risk"),
  getTelegramLog: (limit = 50) =>
    fetchAPI<import("./types").TelegramEntry[]>(`/api/telegram-log?limit=${limit}`),
  getHealth: () => fetchAPI<import("./types").Health>("/api/health"),
  getSettings: () => fetchAPI<import("./types").Settings>("/api/settings"),
  updateSettings: (data: Partial<import("./types").Settings>) =>
    fetchAPI("/api/settings", { method: "POST", body: JSON.stringify(data) }),
  getBotStatus: () => fetchAPI<import("./types").BotStatus>("/api/bot/status"),
  startBot: () => fetchAPI("/api/bot/start", { method: "POST" }),
  stopBot: () => fetchAPI("/api/bot/stop", { method: "POST" }),
  manualOrder: (side: string, symbol = "ETHUSDT") =>
    fetchAPI("/api/manual-order", {
      method: "POST",
      body: JSON.stringify({ side, symbol }),
    }),
  getPositions: () => fetchAPI<import("./types").Trade[]>("/api/positions"),
  closePosition: (tradeId: number) =>
    fetchAPI("/api/close-position/" + tradeId, { method: "POST" }),
  getHeatmap: () => fetchAPI<Record<string, number>>("/api/heatmap"),
  getQuantAnalysis: () => fetchAPI<import("./types").QuantAnalysis>("/api/quant-analysis"),
  getOrderFlow: () => fetchAPI<import("./types").OrderFlowData>("/api/orderflow"),
  runBacktest: (params: { timeframe?: string; days?: number; stop_loss_pct?: number; take_profit_pct?: number; position_size_pct?: number }) =>
    fetchAPI<import("./types").BacktestResult>("/api/backtest", { method: "POST", body: JSON.stringify(params) }),
  getIndicators: () => fetchAPI<import("./types").Indicators>("/api/indicators"),
};

export function createPriceSocket(onMessage: (data: import("./types").TickerData) => void) {
  const wsUrl = API_BASE.replace(/^http/, "ws") + "/ws/prices";
  let ws: WebSocket | null = null;
  let retryCount = 0;

  function connect() {
    ws = new WebSocket(wsUrl);
    ws.onopen = () => { retryCount = 0; };
    ws.onmessage = (e) => {
      try {
        onMessage(JSON.parse(e.data));
      } catch {}
    };
    ws.onclose = () => {
      const delay = Math.min(1000 * 2 ** retryCount, 30000);
      retryCount++;
      setTimeout(connect, delay);
    };
    ws.onerror = () => ws?.close();
  }

  connect();
  return () => { ws?.close(); ws = null; };
}
