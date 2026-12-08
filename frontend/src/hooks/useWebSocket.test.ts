import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient, ApiClientError } from "../api/client";
import { AuthProvider } from "../auth/AuthContext";
import { useWebSocket } from "./useWebSocket";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<object>("../api/client");
  return {
    ...actual,
    apiClient: {
      getAuthConfig: vi.fn(),
      createWsSession: vi.fn(),
      listConversations: vi.fn(),
      getConversation: vi.fn(),
      listMessages: vi.fn(),
      createConversation: vi.fn(),
      addMessage: vi.fn(),
      classifyConversation: vi.fn(),
      promoteToRecord: vi.fn(),
      setLegalHold: vi.fn(),
      listRetentionTasks: vi.fn(),
      runRetention: vi.fn(),
      dsarExport: vi.fn(),
      listInvitations: vi.fn(),
      createInvitation: vi.fn(),
      revokeInvitation: vi.fn()
    }
  };
});

const mockedApi = vi.mocked(apiClient, true);

class MockWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static instances: MockWebSocket[] = [];

  url: string;
  readyState = MockWebSocket.CONNECTING;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  send(payload: string) {
    this.sent.push(payload);
  }

  close() {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.();
  }
}

describe("useWebSocket", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    MockWebSocket.instances = [];
    mockedApi.createWsSession.mockResolvedValue({
      ticket: "ticket-1",
      expiresAt: "2026-02-09T12:01:00+00:00"
    });
    vi.stubGlobal("WebSocket", MockWebSocket as unknown as typeof WebSocket);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("verbindet, subscribed und sendet mark_read", async () => {
    const onEvent = vi.fn();
    const { result } = renderHook(
      () =>
        useWebSocket({
          token: "token",
          onEvent
        }),
      {
        wrapper: ({ children }) => createElement(AuthProvider, null, children),
      }
    );

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1));
    const ws = MockWebSocket.instances[0]!;
    act(() => {
      ws.readyState = MockWebSocket.OPEN;
      ws.onopen?.();
    });
    await waitFor(() => expect(result.current.status).toBe("connected"));

    act(() => {
      result.current.subscribe("conv1");
      result.current.markRead("conv1", "msg1");
    });
    expect(ws.sent).toContain(JSON.stringify({ type: "subscribe_conversation", conversationId: "conv1" }));
    expect(ws.sent).toContain(JSON.stringify({ type: "mark_read", conversationId: "conv1", messageId: "msg1" }));

    act(() => {
      ws.onmessage?.({ data: JSON.stringify({ type: "pong", at: "2026-02-09T12:00:00+00:00" }) });
    });
    expect(onEvent).toHaveBeenCalledWith({ type: "pong", at: "2026-02-09T12:00:00+00:00" });
  });

  it("reconnectet mit backoff nach close", async () => {
    mockedApi.createWsSession
      .mockResolvedValueOnce({
        ticket: "ticket-1",
        expiresAt: "2026-02-09T12:01:00+00:00"
      })
      .mockResolvedValueOnce({
        ticket: "ticket-2",
        expiresAt: "2026-02-09T12:02:00+00:00"
      });

    renderHook(
      () =>
        useWebSocket({
          token: "token",
          onEvent: vi.fn()
        }),
      {
        wrapper: ({ children }) => createElement(AuthProvider, null, children),
      }
    );

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(1));
    const ws = MockWebSocket.instances[0]!;

    act(() => {
      ws.readyState = MockWebSocket.OPEN;
      ws.onopen?.();
      ws.onclose?.();
    });

    await waitFor(() => expect(MockWebSocket.instances.length).toBe(2), { timeout: 3000 });
    expect(mockedApi.createWsSession).toHaveBeenCalledTimes(2);
  });

  it("meldet token_expired über onError", async () => {
    mockedApi.createWsSession.mockRejectedValueOnce(new ApiClientError(401, "token_expired"));
    const onError = vi.fn();

    const { result } = renderHook(
      () =>
        useWebSocket({
          token: "token",
          onEvent: vi.fn(),
          onError
        }),
      {
        wrapper: ({ children }) => createElement(AuthProvider, null, children),
      }
    );

    await waitFor(() => expect(result.current.status).toBe("disconnected"));
    expect(onError).toHaveBeenCalledWith("Sitzung ist abgelaufen. Bitte erneut anmelden.");
  });
});
