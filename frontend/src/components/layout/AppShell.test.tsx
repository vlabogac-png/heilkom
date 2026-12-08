import { MemoryRouter, Route, Routes } from "react-router-dom";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../../auth/AuthContext";
import type { AuthSession } from "../../types/domain";
import { AppShell } from "./AppShell";

const practitionerSession: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "hpA",
  role: "PRACTITIONER",
  purpose: "treatment",
  exp: 9999999999
};

const adminSession: AuthSession = {
  token: "token",
  tenantId: "tenantA",
  actorId: "adminA",
  role: "PRACTICE_ADMIN",
  purpose: "compliance",
  exp: 9999999999
};

const renderWithRoute = (session: AuthSession, initialPath: string) =>
  render(
    <AuthProvider initialSession={session}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/app" element={<AppShell />}>
            <Route path="chat" element={<div>Chat Inhalt</div>} />
            <Route path="patients" element={<div>Patients Inhalt</div>} />
            <Route path="compliance/tasks" element={<div>Retention Inhalt</div>} />
            <Route path="compliance/dsar" element={<div>DSAR Inhalt</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthProvider>
  );

describe("AppShell", () => {
  it("zeigt rollenbasierte Navigation für Practitioner", async () => {
    renderWithRoute(practitionerSession, "/app/patients");

    expect(screen.getAllByRole("link", { name: "Chat" }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Patienten" }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Compliance" }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "DSAR" }).length).toBeGreaterThan(0);
  });

  it("meldet über Abmelden ab", async () => {
    renderWithRoute(adminSession, "/app/compliance/tasks");
    await userEvent.click(screen.getByRole("button", { name: "Abmelden" }));

    await waitFor(() => expect(screen.queryByRole("button", { name: "Abmelden" })).not.toBeInTheDocument());
  });

  it("rendert auf Chat-Route nur Outlet ohne Header", async () => {
    renderWithRoute(adminSession, "/app/chat");

    expect(screen.getByText("Chat Inhalt")).toBeInTheDocument();
    expect(screen.queryByText("HeilKom")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Abmelden" })).not.toBeInTheDocument();
  });
});
