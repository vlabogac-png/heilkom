import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import type { AuthSession, Invitation } from "../types/domain";
import { PatientsPage } from "./PatientsPage";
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
      issueInvitationLink: vi.fn()
    }
  };
});

const mockedApi = vi.mocked(apiClient, true);

const session: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "hpA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 9999999999
};

const invitation: Invitation = {
  id: "inv-1",
  tenantId: "tenantA",
  patientEmail: "patient@example.org",
  patientDisplayName: "Max Mustermann",
  firstName: "Max",
  lastName: "Mustermann",
  birthDate: "1990-05-01",
  status: "OPEN",
  createdAt: "2026-02-09T12:00:00+00:00",
  createdBy: "hpA",
  expiresAt: "2026-02-16T12:00:00+00:00",
  revokedAt: null,
};

describe("PatientsPage", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.listInvitations.mockResolvedValue([invitation]);
    mockedApi.createInvitation.mockResolvedValue({
      ...invitation,
      id: "inv-2",
      patientEmail: "neu@example.org"
    });
    mockedApi.revokeInvitation.mockResolvedValue({
      ...invitation,
      status: "REVOKED",
      revokedAt: "2026-02-09T12:01:00+00:00",
      idempotent: false
    });
    mockedApi.issueInvitationLink.mockResolvedValue({
      invitationId: "inv-1",
      inviteUrl: "http://localhost:8080/register#t=rotated-token",
      expiresAt: invitation.expiresAt,
    });
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: vi.fn().mockResolvedValue(undefined) }
    });
  });

  const renderPage = () =>
    render(
      <AuthProvider initialSession={session}>
        <MemoryRouter>
          <PatientsPage />
        </MemoryRouter>
      </AuthProvider>
    );

  it("lädt Einladungen und erstellt neue Einladung", async () => {
    renderPage();
    await waitFor(() =>
      expect(mockedApi.listInvitations).toHaveBeenCalledWith(session.token, { limit: 200 })
    );

    await userEvent.type(screen.getByLabelText("Vorname"), "Neue");
    await userEvent.type(screen.getByLabelText("Nachname"), "Person");
    await userEvent.type(screen.getByLabelText("Patient E-Mail"), "neu@example.org");
    await userEvent.selectOptions(screen.getByLabelText("Gültigkeit in Tagen"), "14");
    await userEvent.click(screen.getByRole("button", { name: "Einladung erstellen" }));

    await waitFor(() =>
      expect(mockedApi.createInvitation).toHaveBeenCalledWith(
        session.token,
        expect.objectContaining({
          patientEmail: "neu@example.org",
          patientDisplayName: "Neue Person",
          firstName: "Neue",
          lastName: "Person",
          birthDate: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
          expiresInDays: 14,
        })
      )
    );
    await waitFor(() => expect(mockedApi.listInvitations).toHaveBeenCalledTimes(2));
  });

  it("widerruft offene Einladung", async () => {
    renderPage();
    await waitFor(() => expect(mockedApi.listInvitations).toHaveBeenCalledTimes(1));

    await userEvent.click(await screen.findByRole("button", { name: "Widerrufen" }));

    await waitFor(() => expect(mockedApi.revokeInvitation).toHaveBeenCalledWith(session.token, "inv-1"));
    await waitFor(() => expect(mockedApi.listInvitations).toHaveBeenCalledTimes(2));
  });

  it("wechselt Status-Filter auf widerrufen", async () => {
    renderPage();
    await waitFor(() => expect(mockedApi.listInvitations).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("tab", { name: /Widerrufen/i }));

    await waitFor(() => expect(mockedApi.listInvitations).toHaveBeenCalledTimes(1));
  });

  it("zeigt Feedback nach Link-Kopie", async () => {
    renderPage();
    await waitFor(() => expect(mockedApi.listInvitations).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("button", { name: "Link kopieren" }));
    await waitFor(() =>
      expect(mockedApi.issueInvitationLink).toHaveBeenCalledWith(session.token, "inv-1")
    );
    expect(await screen.findByRole("button", { name: "Kopiert!" })).toBeInTheDocument();
  });
});
