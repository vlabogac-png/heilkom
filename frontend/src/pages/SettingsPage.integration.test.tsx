import { MemoryRouter, Route, Routes } from "react-router-dom";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import type { AuthSession } from "../types/domain";
import { SettingsPage } from "./SettingsPage";

const { apiClientMock } = vi.hoisted(() => ({
  apiClientMock: {
    getMe: vi.fn(),
    patchMe: vi.fn(),
    uploadMeAvatar: vi.fn(),
    deleteMeAvatar: vi.fn(),
    changePassword: vi.fn(),
    listMySessions: vi.fn(),
    getTenantBranding: vi.fn(),
    patchTenantBranding: vi.fn(),
    uploadTenantLogo: vi.fn(),
    deleteTenantLogo: vi.fn(),
    resetTenantBranding: vi.fn(),
    exportMyData: vi.fn(),
    requestMyDeletion: vi.fn(),
    cancelMyDeletion: vi.fn(),
  },
}));

vi.mock("../api/client", () => ({
  apiClient: apiClientMock,
  ApiClientError: class extends Error {
    status: number;
    code: string;

    constructor(status: number, code: string) {
      super(code);
      this.status = status;
      this.code = code;
    }
  },
}));

const practitionerSession: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "hpA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 4102444800,
  displayName: "Heilpraktiker",
  authMethod: "local",
};

const patientSession: AuthSession = {
  ...practitionerSession,
  actorId: "patA",
  role: "PATIENT",
};

const renderPage = (session: AuthSession = practitionerSession) =>
  render(
    <AuthProvider initialSession={session}>
      <MemoryRouter initialEntries={["/app/settings"]}>
        <Routes>
          <Route path="/app/settings" element={<SettingsPage />} />
          <Route path="/app/chat" element={<div>Chat Ziel</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>
  );

describe("SettingsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    apiClientMock.getMe.mockResolvedValue({
      userId: "u1",
      tenantId: "tenantA",
      actorId: "hpA",
      email: "hp@example.org",
      displayName: "Heilpraktiker",
      firstName: "Anna",
      lastName: "Heil",
      role: "PRACTITIONER",
      purpose: "treatment",
      authMethod: "local",
      avatarUrl: null,
      createdAt: "2026-02-10T10:00:00Z",
      updatedAt: "2026-02-10T10:00:00Z",
      consentGivenAt: null,
      deletionStatus: null,
      deletionRequestedAt: null,
      deletionScheduledAt: null,
    });
    apiClientMock.listMySessions.mockResolvedValue([]);
    apiClientMock.getTenantBranding.mockResolvedValue({
      tenantId: "tenantA",
      primaryColor: "162 61% 26%",
      accentColor: "217 82% 57%",
      logoUrl: null,
      updatedAt: "2026-02-10T10:00:00Z",
      updatedBy: "hpA",
    });
    apiClientMock.patchMe.mockResolvedValue({
      userId: "u1",
      displayName: "Dr. Anna Heil",
      firstName: "Anna",
      lastName: "Heil",
      updatedAt: "2026-02-11T10:00:00Z",
    });
  });

  it("zeigt Profil- und Rollendaten", async () => {
    renderPage();
    expect(screen.getByRole("heading", { name: "Einstellungen" })).toBeVisible();
    await waitFor(() => expect(apiClientMock.getMe).toHaveBeenCalled());
    expect(screen.getAllByText("Heilpraktiker").length).toBeGreaterThan(0);
    expect(screen.getByText("Behandlung")).toBeVisible();
  });

  it("zeigt patientenspezifische Tabs", async () => {
    apiClientMock.getMe.mockResolvedValueOnce({
      userId: "u2",
      tenantId: "tenantA",
      actorId: "patA",
      email: "pat@example.org",
      displayName: "Patient A",
      firstName: "Patient",
      lastName: "A",
      role: "PATIENT",
      purpose: "treatment",
      authMethod: "local",
      avatarUrl: null,
      createdAt: "2026-02-10T10:00:00Z",
      updatedAt: "2026-02-10T10:00:00Z",
      consentGivenAt: "2026-02-10T10:00:00Z",
      deletionStatus: null,
      deletionRequestedAt: null,
      deletionScheduledAt: null,
    });
    renderPage(patientSession);
    await waitFor(() => expect(apiClientMock.getMe).toHaveBeenCalled());
    expect(screen.getByRole("tab", { name: "Datenschutz" })).toBeVisible();
    expect(screen.queryByRole("tab", { name: "Praxis" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Profil bearbeiten" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Name ändern" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Profilbild ändern" })).not.toBeInTheDocument();
    expect(screen.getByText(/von der Praxis verwaltet/i)).toBeVisible();
  });

  it("speichert Profil", async () => {
    renderPage();
    await waitFor(() => expect(apiClientMock.getMe).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("button", { name: "Profil bearbeiten" }));
    await userEvent.click(screen.getByRole("button", { name: "Name ändern" }));
    const input = screen.getByLabelText("Anzeigename");
    await userEvent.clear(input);
    await userEvent.type(input, "Dr. Anna Heil");
    await userEvent.click(screen.getByRole("button", { name: "Speichern" }));

    await waitFor(() => {
      expect(apiClientMock.patchMe).toHaveBeenCalledWith("token", {
        displayName: "Dr. Anna Heil",
        firstName: "Anna",
        lastName: "Heil",
      });
    });
    expect(screen.getByText("Profil gespeichert.")).toBeVisible();
  });

  it("zeigt Name/Profilbild Optionen erst nach Klick auf Profil bearbeiten", async () => {
    renderPage();
    await waitFor(() => expect(apiClientMock.getMe).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Name ändern" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Profilbild ändern" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Profil bearbeiten" }));

    expect(screen.getByRole("button", { name: "Name ändern" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Profilbild ändern" })).toBeVisible();
  });

  it("zeigt branding-editor auch für practitioner (mvp override)", async () => {
    renderPage();
    await waitFor(() => expect(apiClientMock.getMe).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("tab", { name: "Praxis" }));

    expect(screen.getByRole("button", { name: "Branding speichern" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Standardwerte laden" })).toBeVisible();
    expect(screen.getByText("Logo hochladen")).toBeVisible();
  });
});
