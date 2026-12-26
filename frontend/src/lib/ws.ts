"use client";

import { useEffect, useRef, useState } from "react";

export interface LiveEventMessage {
  event: string;
  data: Record<string, unknown>;
}

const DEFAULT_WS_URL = "ws://localhost:8000/ws/live";

export function useLiveSocket(onMessage: (msg: LiveEventMessage) => void) {
  const [connected, setConnected] = useState(false);
  const cbRef = useRef(onMessage);
  cbRef.current = onMessage;

  useEffect(() => {
    let rawUrl = (process.env.NEXT_PUBLIC_WS_URL || DEFAULT_WS_URL).trim();
    // Prevent mixed-content blocking when served over HTTPS on Vercel
    if (typeof window !== "undefined" && window.location.protocol === "https:" && rawUrl.startsWith("ws://")) {
      rawUrl = rawUrl.replace(/^ws:\/\//, "wss://");
    }
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      try {
        ws = new WebSocket(rawUrl);
        ws.onopen = () => {
          if (disposed) return;
          setConnected(true);
          pingTimer = setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
              ws.send("ping");
            }
          }, 25000);
        };
        ws.onmessage = (evt) => {
          try {
            const parsed = JSON.parse(evt.data) as LiveEventMessage;
            cbRef.current(parsed);
          } catch {
            // Ignore non-JSON frames
          }
        };
        ws.onclose = () => {
          setConnected(false);
          if (pingTimer) clearInterval(pingTimer);
          if (!disposed) {
            reconnectTimer = setTimeout(connect, 2500);
          }
        };
        ws.onerror = () => {
          ws?.close();
        };
      } catch {
        setConnected(false);
        if (!disposed) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      }
    };

    connect();
    return () => {
      disposed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      ws?.close();
    };
  }, []);

  return { connected };
}
