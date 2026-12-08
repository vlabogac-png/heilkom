import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import type { AuthSession, DsarExport } from "../types/domain";
import { ComplianceDsarPage } from "./ComplianceDsarPage";
import { apiClient } from "../api/client";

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
      revokeInvitation: vi.fn(),
    },
  };
});

const mockedApi = vi.mocked(apiClient, true);

const session: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "dpoA",
  role: "DPO_AUDITOR",
  purpose: "dsar",
  exp: 9999999999,
};

const sampleExport: DsarExport = {
  tenantId: "tenantA",
  patientId: "patient1",
  conversations: [{ id: "conv-1", classification: "NON_RECORD" }],
  messages: [
    {
      id: "msg-1",
      conversation_id: "conv-1",
      sender_id: "patient1",
      body: "Hallo",
      created_at: "2026-02-16T10:00:00+00:00",
      promoted_to_record: 0,
    },
  ],
  attachments: [{ id: "att-1", filename: "befund.pdf", sizeBytes: 1234 }],
  messageReads: [{ id: "read-1", message_id: "msg-1", reader_id: "hpA" }],
  records: [
    {
      id: "rec-1",
      source_message_id: "msg-1",
      source_conversation_id: "conv-1",
      created_at: "2026-02-16T10:01:00+00:00",
      retention_until: "2036-02-16T10:01:00+00:00",
      content_snapshot: "Hallo",
    },
  ],
  invitations: [{ id: "inv-1", status: "ACCEPTED" }],
  auditEvents: [{ id: "audit-1", action: "dsar_export_generated" }],
};

describe("ComplianceDsarPage", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.dsarExport.mockResolvedValue(sampleExport);
  });

  const renderPage = () =>
    render(
      <AuthProvider initialSession={session}>
        <MemoryRouter>
          <ComplianceDsarPage />
        </MemoryRouter>
      </AuthProvider>
    );

  it("zeigt strukturierte Sektionen statt Rohdump", async () => {
    renderPage();
    await userEvent.type(screen.getByPlaceholderText("patientId"), "patient1");
    await userEvent.click(screen.getByRole("button", { name: "DSAR Export laden" }));

    await waitFor(() => expect(mockedApi.dsarExport).toHaveBeenCalledWith(session.token, "patient1"));
    expect(await screen.findByText("Export-Metadaten")).toBeVisible();
    expect(screen.getByRole("button", { name: "JSON herunterladen" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Als PDF speichern" })).toBeVisible();
    expect(screen.getAllByText("Konversationen").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: /Audit-Events/i })).toBeVisible();
  });
});
