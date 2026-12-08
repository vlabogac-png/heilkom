import { act, renderHook } from "@testing-library/react";
import { createElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient, ApiClientError } from "../api/client";
import { AuthProvider } from "../auth/AuthContext";
import { useMessages } from "./useMessages";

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
      uploadAttachments: vi.fn(),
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

describe("useMessages", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.listMessages.mockResolvedValue({
      items: [
        {
          id: "msg1",
          conversationId: "conv1",
          senderId: "hpA",
          body: "Hallo",
          createdAt: "2026-02-09T12:00:00+00:00",
          promotedToRecord: false,
          messageType: "TEXT",
          readBy: []
        }
      ],
      nextCursor: "cursor-2"
    });
    mockedApi.addMessage.mockResolvedValue({
      id: "msg2",
      conversationId: "conv1",
      createdAt: "2026-02-09T12:01:00+00:00"
    });
    mockedApi.uploadAttachments.mockResolvedValue({ items: [] });
    mockedApi.promoteToRecord.mockResolvedValue({ idempotent: true });
  });

  it("lädt Nachrichten und Cursor", async () => {
    const { result } = renderHook(() => useMessages("token"), {
      wrapper: ({ children }) => createElement(AuthProvider, null, children),
    });

    await act(async () => {
      await result.current.load("conv1");
    });

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0]?.id).toBe("msg1");
    expect(result.current.cursor).toBe("cursor-2");
  });

  it("sendet Nachricht und zeigt sie sofort optimistisch an", async () => {
    mockedApi.listMessages.mockResolvedValueOnce({
      items: [
        {
          id: "msg1",
          conversationId: "conv1",
          senderId: "hpA",
          body: "Hallo",
          createdAt: "2026-02-09T12:00:00+00:00",
          promotedToRecord: false,
          messageType: "TEXT",
          readBy: []
        },
        {
          id: "msg2",
          conversationId: "conv1",
          senderId: "hpA",
          body: "Neue Nachricht",
          createdAt: "2026-02-09T12:01:00+00:00",
          promotedToRecord: false,
          messageType: "TEXT",
          readBy: ["hpA"]
        }
      ],
      nextCursor: undefined
    });

    const { result } = renderHook(() => useMessages("token"), {
      wrapper: ({ children }) => createElement(AuthProvider, null, children),
    });

    let ok = false;
    await act(async () => {
      ok = await result.current.send("conv1", "Neue Nachricht");
    });

    expect(ok).toBe(true);
    expect(mockedApi.addMessage).toHaveBeenCalledWith(
      "token",
      "conv1",
      expect.objectContaining({ body: "Neue Nachricht" })
    );
    expect(result.current.messages.some((item) => item.id === "msg2" && item.body === "Neue Nachricht")).toBe(true);
  });

  it("sendet Datei-only Nachricht mit allowEmptyBody", async () => {
    const { result } = renderHook(() => useMessages("token"), {
      wrapper: ({ children }) => createElement(AuthProvider, null, children),
    });

    const file = new File(["content"], "befund.pdf", { type: "application/pdf" });
    let ok = false;
    await act(async () => {
      ok = await result.current.send("conv1", "", [file]);
    });

    expect(ok).toBe(true);
    expect(mockedApi.addMessage).toHaveBeenCalledWith(
      "token",
      "conv1",
      expect.objectContaining({ body: "", allowEmptyBody: true })
    );
    expect(mockedApi.uploadAttachments).toHaveBeenCalledWith(
      "token",
      "conv1",
      expect.any(String),
      [{ file }]
    );
  });

  it("promote mapped fehler bei 403", async () => {
    mockedApi.promoteToRecord.mockRejectedValueOnce(new ApiClientError(403, "forbidden"));
    const { result } = renderHook(() => useMessages("token"), {
      wrapper: ({ children }) => createElement(AuthProvider, null, children),
    });

    let ok = true;
    await act(async () => {
      ok = await result.current.promote("msg1", "conv1");
    });

    expect(ok).toBe(false);
    expect(result.current.error).toBe("Kein Zugriff auf diese Nachricht. (Code: forbidden)");
  });

  it("clear entfernt Cache", async () => {
    const { result } = renderHook(() => useMessages("token"), {
      wrapper: ({ children }) => createElement(AuthProvider, null, children),
    });

    await act(async () => {
      await result.current.load("conv1");
    });
    expect(result.current.messages).toHaveLength(1);

    act(() => {
      result.current.clear();
    });

    expect(result.current.messages).toHaveLength(0);
    expect(result.current.cursor).toBeUndefined();
  });
});
