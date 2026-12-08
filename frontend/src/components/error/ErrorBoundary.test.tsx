import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../auth/AuthContext";
import * as reload from "../../utils/reload";
import { AppErrorBoundary } from "./AppErrorBoundary";
import { ErrorBoundary } from "./ErrorBoundary";

const Boom = () => {
  throw new Error("boom");
};

describe("ErrorBoundary", () => {
  it("renders fallback when a child throws", () => {
    render(
      <ErrorBoundary fallback={({ errorId }) => <div>Fallback {errorId}</div>}>
        <Boom />
      </ErrorBoundary>
    );
    expect(screen.getByText(/Fallback/)).toBeInTheDocument();
  });
});

describe("AppErrorBoundary", () => {
  it("offers reload action", async () => {
    const user = userEvent.setup();
    const reloadSpy = vi.spyOn(reload, "reloadPage").mockImplementation(() => {});

    render(
      <AuthProvider>
        <BrowserRouter>
          <AppErrorBoundary>
            <Boom />
          </AppErrorBoundary>
        </BrowserRouter>
      </AuthProvider>
    );

    expect(screen.getByText("Unerwarteter Fehler")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Neu laden" }));
    expect(reloadSpy).toHaveBeenCalledTimes(1);

    reloadSpy.mockRestore();
  });
});
