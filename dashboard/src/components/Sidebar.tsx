"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  CandlestickChart,
  History,
  BarChart3,
  ShieldAlert,
  Send,
  HeartPulse,
  Settings,
  Bell,
  Bot,
  Database,
  Activity,
  FlaskConical,
  LogOut,
} from "lucide-react";
import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api, createPriceSocket } from "@/lib/api";
import type { TickerData, BotStatus } from "@/lib/types";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/trading", label: "Live Trading", icon: CandlestickChart },
  { href: "/history", label: "Trade History", icon: History },
  { href: "/performance", label: "Performance", icon: BarChart3 },
  { href: "/risk", label: "Risk Management", icon: ShieldAlert },
  { href: "/data", label: "Data & Average", icon: Database },
  { href: "/orderflow", label: "Order Flow", icon: Activity },
  { href: "/backtest", label: "Backtesting", icon: FlaskConical },
  { href: "/telegram", label: "Telegram Log", icon: Send },
  { href: "/health", label: "System Health", icon: HeartPulse },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const [ethPrice, setEthPrice] = useState<number | null>(null);
  const [ethChange, setEthChange] = useState<number>(0);
  const [botStatus, setBotStatus] = useState<BotStatus>({ running: false, pid: null });
  const [notifications, setNotifications] = useState(0);

  const handleTicker = useCallback((data: TickerData) => {
    if (data.symbol === "ETHUSDT") {
      setEthPrice(data.price);
      setEthChange(data.change);
    }
  }, []);

  useEffect(() => {
    const unsub = createPriceSocket(handleTicker);
    const interval = setInterval(async () => {
      try {
        const s = await api.getBotStatus();
        setBotStatus(s);
      } catch {}
    }, 5000);
    api.getBotStatus().then(setBotStatus).catch(() => {});
    return () => { unsub(); clearInterval(interval); };
  }, [handleTicker]);

  return (
    <aside className="fixed top-0 left-0 h-screen w-64 bg-sidebar border-r border-border flex flex-col z-50">
      {/* Logo */}
      <div className="p-5 border-b border-border">
        <div className="flex items-center gap-2">
          <Bot className="w-7 h-7 text-accent" />
          <span className="text-lg font-bold tracking-tight text-foreground">
            Trading Bot
          </span>
        </div>
        <div className="mt-1 text-xs text-muted">Binance Demo · ETH/USDT</div>
      </div>

      {/* Live Price */}
      <div className="px-5 py-3 border-b border-border">
        <div className="text-xs text-muted mb-1">ETH/USDT</div>
        <div className="flex items-baseline gap-2">
          <span className="text-xl font-mono font-bold">
            {ethPrice ? `$${ethPrice.toFixed(2)}` : "—"}
          </span>
          <span
            className={`text-xs font-medium ${
              ethChange >= 0 ? "text-green" : "text-red"
            }`}
          >
            {ethChange >= 0 ? "+" : ""}
            {ethChange.toFixed(2)}%
          </span>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 py-3 overflow-y-auto">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-3 px-5 py-2.5 text-sm transition-colors ${
                active
                  ? "bg-accent/10 text-accent border-r-2 border-accent"
                  : "text-muted hover:text-foreground hover:bg-card-hover"
              }`}
            >
              <Icon className="w-4 h-4" />
              {label}
            </Link>
          );
        })}
      </nav>

      {/* Bottom section */}
      <div className="p-4 border-t border-border space-y-3">
        {/* Notification bell */}
        <button
          className="flex items-center gap-2 w-full text-sm text-muted hover:text-foreground transition-colors"
          onClick={() => setNotifications(0)}
        >
          <div className="relative">
            <Bell className="w-4 h-4" />
            {notifications > 0 && (
              <span className="absolute -top-1 -right-1 w-3 h-3 bg-red rounded-full text-[8px] flex items-center justify-center text-white">
                {notifications}
              </span>
            )}
          </div>
          Notifications
        </button>

        {/* Bot status */}
        <div className="flex items-center gap-2 text-sm">
          <div
            className={`w-2 h-2 rounded-full ${
              botStatus.running ? "bg-green animate-pulse-green" : "bg-red"
            }`}
          />
          <span className={botStatus.running ? "text-green" : "text-red"}>
            Bot {botStatus.running ? "Running" : "Stopped"}
          </span>
        </div>

        {/* Logout */}
        <button
          className="flex items-center gap-2 w-full text-sm text-muted hover:text-red transition-colors mt-2"
          onClick={async () => {
            await fetch("/api/auth/logout", { method: "POST" });
            window.location.href = "/login";
          }}
        >
          <LogOut className="w-4 h-4" />
          Logout
        </button>
      </div>
    </aside>
  );
}
