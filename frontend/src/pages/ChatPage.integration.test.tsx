import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import type { AuthSession } from "../types/domain";
import { ChatPage } from "./ChatPage";
import { apiClient } from "../api/client";
import { useConversationEncryption } from "../hooks/useConversationEncryption";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<object>("../api/client");
  return {
    ...actual,
    apiClient: {
      getAuthConfig: vi.fn(),
      getTenantBranding: vi.fn(),
      createWsSession: vi.fn(),
      listConversations: vi.fn(),
      getConversation: vi.fn(),
      listMessages: vi.fn(),
      createConversation: vi.fn(),
      addMessage: vi.fn(),
      uploadAttachments: vi.fn(),
      promoteToRecord: vi.fn(),
      setLegalHold: vi.fn(),
      listRetentionTasks: vi.fn(),
      runRetention: vi.fn(),
      dsarExport: vi.fn(),
      listInvitations: vi.fn(),
      createInvitation: vi.fn(),
      revokeInvitation: vi.fn(),
      meAvatarUrl: vi.fn(),
    }
  };
});

vi.mock("../hooks/useConversationEncryption", () => ({
  useConversationEncryption: vi.fn(),
}));

const mockedApi = vi.mocked(apiClient, true);
const mockedEncryption = vi.mocked(useConversationEncryption);

const session: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "hpA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 9999999999
};

const complianceSession: AuthSession = {
  token: "token-admin",
  tenantId: "tenantA",
  actorId: "adminA",
  role: "PRACTICE_ADMIN",
  purpose: "compliance",
  exp: 9999999999,
};

describe("ChatPage", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.listConversations.mockResolvedValue({
      items: [
        {
          id: "conv1",
          tenantId: "tenantA",
          patientId: "patient1",
          classification: "UNCLASSIFIED",
          lastMessageAt: "2026-02-09T12:00:00+00:00",
          legalHold: false
        }
      ]
    });
    mockedApi.getConversation.mockResolvedValue({
      id: "conv1",
      tenantId: "tenantA",
      patientId: "patient1",
      classification: "UNCLASSIFIED",
      classificationReason: null,
      classifiedAt: null,
      classifiedBy: null,
      retentionUntil: null,
      legalHold: false,
      legalHoldReason: null,
      legalHoldSetBy: null,
      createdAt: "2026-02-09T11:55:00+00:00",
      lastMessageAt: "2026-02-09T12:00:00+00:00"
    });
    mockedApi.listMessages.mockResolvedValue({ items: [] });
    mockedApi.createWsSession.mockRejectedValue(new Error("ws_unavailable"));
    mockedApi.getTenantBranding.mockResolvedValue({
      tenantId: "tenantA",
      primaryColor: "162 61% 26%",
      accentColor: "217 82% 57%",
      logoUrl: null,
      updatedAt: "2026-02-09T12:00:00+00:00",
      updatedBy: "hpA",
    });
    mockedApi.meAvatarUrl.mockReturnValue("/v1/users/me/avatar");
    mockedApi.addMessage.mockResolvedValue({
      id: "m1",
      conversationId: "conv1",
      createdAt: "2026-02-09T12:00:00+00:00"
    });
    mockedApi.uploadAttachments.mockResolvedValue({ items: [] });
    mockedApi.createConversation.mockResolvedValue({
      id: "conv2",
      tenantId: "tenantA",
      patientId: "patient2",
      classification: "RECORD_RELEVANT",
      lastMessageAt: "2026-02-09T12:01:00+00:00",
      legalHold: false
    });
    mockedApi.promoteToRecord.mockResolvedValue({ idempotent: true });
    mockedApi.setLegalHold.mockResolvedValue({ legalHold: true });
    mockedApi.listInvitations.mockResolvedValue([]);
    mockedEncryption.mockReturnValue({
      decryptBody: vi.fn(async (_conversationId: string, body: string) => body),
      encryptBody: vi.fn(async (_conversationId: string, body: string) => `enc:${body}`),
      getConversationKey: vi.fn(async () => null),
      error: null,
      ready: true,
      deviceKeyId: "dev-1",
      isEncryptedMessageBody: vi.fn(() => false),
    });
  });

  it("lädt Konversationen und sendet Nachricht", async () => {
    render(
      <AuthProvider initialSession={session}>
        <MemoryRouter>
          <ChatPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(mockedApi.listConversations).toHaveBeenCalled());
    expect((await screen.findAllByText("patient1")).length).toBeGreaterThan(0);

    const input = screen.getByLabelText("Nachricht eingeben");
    await userEvent.type(input, "Hallo Patient");
    await userEvent.click(screen.getByLabelText("Nachricht senden"));

    await waitFor(() => expect(mockedApi.addMessage).toHaveBeenCalled());
    expect(mockedApi.addMessage).toHaveBeenCalledWith(
      "token",
      "conv1",
      expect.objectContaining({ body: "enc:Hallo Patient" })
    );
  });

  it.skip("legt neue Konversation über Plus-Dialog an", async () => {
    mockedApi.listInvitations.mockResolvedValue([
      {
        id: "inv1",
        tenantId: "tenantA",
        patientEmail: "patient2@example.org",
        patientDisplayName: "Patient Zwei",
        patientId: "patient2",
        status: "OPEN",
        createdAt: "2026-02-09T11:58:00+00:00",
        createdBy: "hpA",
        expiresAt: "2026-02-16T11:58:00+00:00",
        revokedAt: null
      }
    ]);

    render(
      <AuthProvider initialSession={session}>
        <MemoryRouter>
          <ChatPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(mockedApi.listConversations).toHaveBeenCalled());

    await userEvent.click(await screen.findByLabelText("Neue Konversation"));
    await userEvent.click(await screen.findByRole("button", { name: /patient zwei/i }));
    await userEvent.click(screen.getByRole("button", { name: "Konversation anlegen" }));

    await waitFor(() => expect(mockedApi.createConversation).toHaveBeenCalledTimes(1));
    const [token, payload] = mockedApi.createConversation.mock.calls[0] ?? [];
    expect(token).toBe(session.token);
    expect(payload).toEqual({
      conversationId: expect.stringMatching(/^conv-/),
      patientId: "patient2"
    });
  });

  it("fordert Begründung beim Setzen von Legal Hold", async () => {
    render(
      <AuthProvider initialSession={complianceSession}>
        <MemoryRouter>
          <ChatPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(mockedApi.listConversations).toHaveBeenCalled());
    await userEvent.click(screen.getByLabelText("Chat-Aktionen"));
    await userEvent.click(screen.getByRole("menuitem", { name: "Legal Hold setzen" }));

    expect(await screen.findByText("Legal Hold aktivieren")).toBeVisible();
    await userEvent.type(screen.getByLabelText("Begründung für Legal Hold"), "Rechtsstreit läuft");
    await userEvent.click(screen.getByRole("button", { name: "Legal Hold setzen" }));

    await waitFor(() =>
      expect(mockedApi.setLegalHold).toHaveBeenCalledWith(complianceSession.token, "conv1", {
        active: true,
        reason: "Rechtsstreit läuft",
      })
    );
  });
});
