"use client";
import { useState, useEffect, useCallback, useRef } from "react";

export function useAutoRefresh<T>(
  fetcher: () => Promise<T>,
  intervalMs = 10000
): { data: T | null; loading: boolean; error: string | null; refresh: () => void; countdown: number } {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [countdown, setCountdown] = useState(intervalMs / 1000);
  const intervalRef = useRef(intervalMs);
  intervalRef.current = intervalMs;

  const refresh = useCallback(async () => {
    try {
      const result = await fetcher();
      setData(result);
      setError(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Fetch failed");
    } finally {
      setLoading(false);
      setCountdown(intervalRef.current / 1000);
    }
  }, [fetcher]);

  useEffect(() => {
    refresh();
    const dataTimer = setInterval(refresh, intervalMs);
    const countdownTimer = setInterval(() => {
      setCountdown((c) => (c > 1 ? c - 1 : intervalMs / 1000));
    }, 1000);
    return () => { clearInterval(dataTimer); clearInterval(countdownTimer); };
  }, [refresh, intervalMs]);

  return { data, loading, error, refresh, countdown };
}
