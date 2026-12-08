import { act, renderHook } from "@testing-library/react";
import { createElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { AuthProvider } from "../auth/AuthContext";
import { useConversations } from "./useConversations";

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
      promoteToRecord: vi.fn(),
      setLegalHold: vi.fn(),
      listRetentionTasks: vi.fn(),
      runRetention: vi.fn(),
      dsarExport: vi.fn(),
      listInvitations: vi.fn(),
    },
  };
});

const token = "test-token";

describe("useConversations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads conversation list", async () => {
    vi.mocked(apiClient.listConversations).mockResolvedValue({
      items: [],
      nextCursor: undefined
    });

    const { result } = renderHook(() => useConversations(token), {
      wrapper: ({ children }) =>
        createElement(AuthProvider, null, children),
    });

    await act(async () => {
      await result.current.loadList();
    });

    expect(apiClient.listConversations).toHaveBeenCalledWith("test-token", { cursor: undefined, limit: 25 });
  });

  it("creates conversation", async () => {
    vi.mocked(apiClient.createConversation).mockResolvedValue({
      id: "conv2",
      tenantId: "tenant1",
      patientId: "patient1",
      classification: "RECORD_RELEVANT",
      lastMessageAt: "2026-02-09T12:00:00+00:00",
      legalHold: false
    });

    const { result } = renderHook(() => useConversations(token), {
      wrapper: ({ children }) =>
        createElement(AuthProvider, null, children),
    });

    let created = false;
    await act(async () => {
      created = await result.current.create("conv2", "patient1");
    });

    expect(created).toBe(true);
    expect(apiClient.createConversation).toHaveBeenCalled();
  });
});
