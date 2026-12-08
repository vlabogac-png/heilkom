import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient, ApiClientError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { WsEvent } from "../types/domain";

export type WsStatus = "disconnected" | "connecting" | "connected";

interface UseWebSocketOptions {
  token: string;
  onEvent: (event: WsEvent) => void;
  onError?: (message: string) => void;
}

const toWsBase = (raw: string): string =>
  raw
    .trim()
    .replace(/^http:/i, "ws:")
    .replace(/^https:/i, "wss:")
    .replace(/\/+$/, "");

const wsUrl = (ticket: string): string => {
  const env = (import.meta as { env?: Record<string, unknown> }).env ?? {};
  const explicit = typeof env.VITE_HEILKOM_WS_BASE === "string" ? env.VITE_HEILKOM_WS_BASE : "";
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const devDirect = `${protocol}://${window.location.hostname}:18000`;
  const sameOrigin = `${protocol}://${window.location.host}`;
  const base = explicit
    ? toWsBase(explicit)
    : env.DEV
      ? toWsBase(devDirect)
      : toWsBase(sameOrigin);
  return `${base}/ws?ticket=${encodeURIComponent(ticket)}`;
};

export function useWebSocket({ token, onEvent, onError }: UseWebSocketOptions) {
  const { signOut } = useAuth();
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const pingTimerRef = useRef<number | null>(null);
  const reconnectAttemptRef = useRef(0);
  const connectRef = useRef<(() => Promise<void>) | null>(null);
  const stoppedRef = useRef(false);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  const [status, setStatus] = useState<WsStatus>("disconnected");

  const send = useCallback((event: object) => {
    const ws = wsRef.current;
    if (ws?.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(event));
    }
  }, []);

  const scheduleReconnect = useCallback(() => {
    if (stoppedRef.current || reconnectTimerRef.current !== null) {
      return;
    }
    const attempt = reconnectAttemptRef.current;
    const delay = Math.min(8_000, 500 * 2 ** attempt);
    reconnectAttemptRef.current += 1;
    reconnectTimerRef.current = window.setTimeout(() => {
      reconnectTimerRef.current = null;
      if (!stoppedRef.current) {
        void connectRef.current?.();
      }
    }, delay);
  }, []);

  const connect = useCallback(async () => {
    try {
      setStatus("connecting");
      const wsSession = await apiClient.createWsSession(token);
      const ws = new WebSocket(wsUrl(wsSession.ticket));
      wsRef.current = ws;

      ws.onopen = () => {
        setStatus("connected");
        reconnectAttemptRef.current = 0;
        if (pingTimerRef.current !== null) {
          window.clearInterval(pingTimerRef.current);
          pingTimerRef.current = null;
        }
        pingTimerRef.current = window.setInterval(() => {
          send({ type: "ping" });
        }, 30_000);
      };

      ws.onmessage = (raw) => {
        try {
          const event = JSON.parse(raw.data) as WsEvent;
          if (event) onEventRef.current(event);
        } catch {
          /* ignore malformed */
        }
      };

      ws.onclose = () => {
        setStatus("disconnected");
        wsRef.current = null;
        if (pingTimerRef.current !== null) {
          window.clearInterval(pingTimerRef.current);
          pingTimerRef.current = null;
        }
        scheduleReconnect();
      };

      ws.onerror = () => {
        setStatus("disconnected");
        scheduleReconnect();
      };
    } catch (exc) {
      setStatus("disconnected");
      if (exc instanceof ApiClientError && (exc.status === 401 || exc.code === "token_expired")) {
        signOut();
        onError?.("Sitzung ist abgelaufen. Bitte erneut anmelden.");
        return;
      }
      scheduleReconnect();
    }
  }, [token, onError, signOut, scheduleReconnect]);

  connectRef.current = connect;

  useEffect(() => {
    stoppedRef.current = false;
    void connectRef.current?.();
    return () => {
      stoppedRef.current = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (pingTimerRef.current !== null) {
        window.clearInterval(pingTimerRef.current);
        pingTimerRef.current = null;
      }
      wsRef.current?.close();
    };
  }, [connect]);

  const subscribe = useCallback(
    (conversationId: string) => send({ type: "subscribe_conversation", conversationId }),
    [send]
  );

  const unsubscribe = useCallback(
    (conversationId: string) => send({ type: "unsubscribe_conversation", conversationId }),
    [send]
  );

  const markRead = useCallback(
    (conversationId: string, messageId: string) => send({ type: "mark_read", conversationId, messageId }),
    [send]
  );

  return { status, subscribe, unsubscribe, markRead };
}
