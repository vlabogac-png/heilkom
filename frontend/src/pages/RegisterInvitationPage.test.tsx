import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RegisterInvitationPage } from "./RegisterInvitationPage";
import { apiClient } from "../api/client";

const navigateMock = vi.fn();
const signInWithLocalTokensMock = vi.fn();

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return {
    ...actual,
    useNavigate: () => navigateMock,
  };
});

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    signInWithLocalTokens: signInWithLocalTokensMock,
  }),
}));

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return {
    ...actual,
    apiClient: {
      ...actual.apiClient,
      resolvePublicInvitation: vi.fn(),
      startInvitationRegistration: vi.fn(),
    },
  };
});

const mockedApi = vi.mocked(apiClient, true);
const inviteToken = "tokentest-1234567890123456";

const renderPage = () =>
  render(
    <MemoryRouter>
      <RegisterInvitationPage />
    </MemoryRouter>
  );

describe("RegisterInvitationPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
    window.history.replaceState({}, "", `/register#t=${inviteToken}`);
    mockedApi.resolvePublicInvitation.mockResolvedValue({
      invitationId: "inv-1",
      tenantLabel: "tenantA",
      firstName: "Vite",
      lastName: "Link",
      birthDateRequired: true,
      invitedEmail: "vite.link@example.org",
      invitedEmailMasked: "vi***@example.org",
      expiresAt: "2026-02-23T08:00:45+00:00",
    });
    mockedApi.startInvitationRegistration.mockResolvedValue({
      accessToken: "access-token-123",
      refreshToken: "refresh-token-123",
      conversationId: "conv-1",
    });
  });

  it("zeigt Vorname/Nachname und keine entfernten Felder", async () => {
    renderPage();

    await waitFor(() => expect(mockedApi.resolvePublicInvitation).toHaveBeenCalledWith({ token: inviteToken }));

    expect(screen.getByText("Vorname:")).toBeInTheDocument();
    expect(screen.getByText("Vite")).toBeInTheDocument();
    expect(screen.getByText("Nachname:")).toBeInTheDocument();
    expect(screen.getByText("Link")).toBeInTheDocument();
    expect(screen.queryByText(/Eingeladene E-Mail/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Geburtsdatum")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Abweichende E-Mail")).not.toBeInTheDocument();
    expect(screen.getByPlaceholderText("Passwort vergeben")).toBeInTheDocument();
  });

  it("startet die Registrierung erst nach Namensbestätigung", async () => {
    renderPage();
    await waitFor(() => expect(mockedApi.resolvePublicInvitation).toHaveBeenCalledTimes(1));

    await userEvent.type(screen.getByPlaceholderText("Passwort vergeben"), "SehrSicheresPasswort123!");
    await userEvent.type(screen.getByPlaceholderText("Passwort wiederholen"), "SehrSicheresPasswort123!");
    await userEvent.click(screen.getByRole("button", { name: "Registrierung abschließen" }));

    expect(mockedApi.startInvitationRegistration).not.toHaveBeenCalled();
    expect(await screen.findByText("Bitte bestätigen Sie Vorname und Nachname.")).toBeInTheDocument();

    await userEvent.click(screen.getByLabelText("Namensbestätigung"));
    await userEvent.click(screen.getByRole("button", { name: "Registrierung abschließen" }));

    await waitFor(() =>
      expect(mockedApi.startInvitationRegistration).toHaveBeenCalledWith({
        token: inviteToken,
        newPassword: "SehrSicheresPasswort123!",
      })
    );
  });

  it("blockiert schwache Passwörter vor dem API-Aufruf", async () => {
    renderPage();
    await waitFor(() => expect(mockedApi.resolvePublicInvitation).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByLabelText("Namensbestätigung"));
    await userEvent.type(screen.getByPlaceholderText("Passwort vergeben"), "password123");
    await userEvent.type(screen.getByPlaceholderText("Passwort wiederholen"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Registrierung abschließen" }));

    expect(mockedApi.startInvitationRegistration).not.toHaveBeenCalled();
    expect(await screen.findByText(/Passwort ist zu schwach/i)).toBeInTheDocument();
  });

  it("schließt die Registrierung direkt ab und leitet weiter", async () => {
    renderPage();
    await waitFor(() => expect(mockedApi.resolvePublicInvitation).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByLabelText("Namensbestätigung"));
    await userEvent.type(screen.getByPlaceholderText("Passwort vergeben"), "SehrSicheresPasswort123!");
    await userEvent.type(screen.getByPlaceholderText("Passwort wiederholen"), "SehrSicheresPasswort123!");
    await userEvent.click(screen.getByRole("button", { name: "Registrierung abschließen" }));

    await waitFor(() => expect(mockedApi.startInvitationRegistration).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(signInWithLocalTokensMock).toHaveBeenCalledWith("access-token-123", "refresh-token-123"));
    expect(await screen.findByText("Ihre Registrierung ist abgeschlossen.")).toBeInTheDocument();
  });
});
