import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import type { AuthSession } from "../types/domain";
import { ComplianceTasksPage } from "./ComplianceTasksPage";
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
      revokeInvitation: vi.fn()
    }
  };
});

const mockedApi = vi.mocked(apiClient, true);

const adminSession: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "adminA",
  role: "PRACTICE_ADMIN",
  purpose: "compliance",
  exp: 9999999999
};

const practitionerSession: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "hpA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 9999999999
};

describe("ComplianceTasksPage", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
  });

  beforeEach(() => {
    mockedApi.listRetentionTasks.mockResolvedValue([]);
    mockedApi.runRetention.mockResolvedValue({
      deletedConversations: 0,
      deletedRecordEntries: 0,
      executedAt: "2026-02-09T12:00:00+00:00"
    });
  });

  it("zeigt retention-run fuer practitioner (mvp override) und admin", async () => {
    const { unmount } = render(
      <AuthProvider initialSession={practitionerSession}>
        <MemoryRouter>
          <ComplianceTasksPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(mockedApi.listRetentionTasks).toHaveBeenCalled());
    const practitionerRunButton = await screen.findByRole("button", { name: "Retention jetzt ausführen" });
    await userEvent.click(practitionerRunButton);
    await waitFor(() => expect(mockedApi.runRetention).toHaveBeenCalledTimes(1));

    unmount();
    render(
      <AuthProvider initialSession={adminSession}>
        <MemoryRouter>
          <ComplianceTasksPage />
        </MemoryRouter>
      </AuthProvider>
    );

    const runButton = await screen.findByRole("button", { name: "Retention jetzt ausführen" });
    await userEvent.click(runButton);
    await waitFor(() => expect(mockedApi.runRetention).toHaveBeenCalledTimes(2));
  });
});
