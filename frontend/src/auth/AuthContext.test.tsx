import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "./AuthContext";

const base64Url = (value: string): string =>
  btoa(value).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");

const mintUnsignedJwt = (claims: Record<string, unknown>): string => {
  const header = base64Url(JSON.stringify({ alg: "none", typ: "JWT" }));
  const payload = base64Url(JSON.stringify(claims));
  return `${header}.${payload}.x`;
};

const { getAuthConfigMock } = vi.hoisted(() => {
  const getAuthConfigMock = vi.fn(async () => ({
    issuer: "https://issuer.invalid/realms/test",
    clientId: "client",
    audience: "aud",
    scopes: "openid",
    redirectUri: "http://localhost/auth/callback",
    logoutRedirectUri: "http://localhost/login",
  }));
  return { getAuthConfigMock };
});

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return {
    ...actual,
    apiClient: {
      ...actual.apiClient,
      getAuthConfig: getAuthConfigMock,
    },
  };
});

describe("AuthContext token lifecycle", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-02-10T00:00:00.000Z"));
    getAuthConfigMock.mockClear();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it("auto-logs out shortly before expiry when no refresh token exists", async () => {
    const nowEpoch = Math.floor(Date.now() / 1000);
    const token = mintUnsignedJwt({
      tid: "tenantA",
      sub: "hpA",
      role: "PRACTITIONER",
      purpose: "treatment",
      exp: nowEpoch + 70,
    });

    const { result } = renderHook(() => useAuth(), { wrapper: AuthProvider });

    act(() => {
      result.current.signInWithToken(token);
    });
    expect(result.current.session?.token).toBe(token);

    // exp=70s -> action at 10s before expiry (70-60)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(result.current.session).toBeNull();
  });

  it("refreshes access token when refresh token exists", async () => {
    const nowEpoch = Math.floor(Date.now() / 1000);
    const token = mintUnsignedJwt({
      tid: "tenantA",
      sub: "hpA",
      role: "PRACTITIONER",
      purpose: "treatment",
      exp: nowEpoch + 70,
    });

    const nextToken = mintUnsignedJwt({
      tid: "tenantA",
      sub: "hpA",
      role: "PRACTITIONER",
      purpose: "treatment",
      exp: nowEpoch + 600,
    });

    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({ access_token: nextToken, refresh_token: "rt2" }),
    })) as unknown as typeof fetch;
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useAuth(), { wrapper: AuthProvider });

    act(() => {
      result.current.signInWithOidcTokens(token, "rt1");
    });
    expect(result.current.session?.token).toBe(token);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
      // allow the refresh async flow to progress
      await Promise.resolve();
    });

    expect(getAuthConfigMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(result.current.session?.token).toBe(nextToken);
  });

  it("shows refresh warning and logs out after grace period when refresh fails", async () => {
    const nowEpoch = Math.floor(Date.now() / 1000);
    const token = mintUnsignedJwt({
      tid: "tenantA",
      sub: "hpA",
      role: "PRACTITIONER",
      purpose: "treatment",
      exp: nowEpoch + 70,
    });

    const fetchMock = vi.fn(async () => ({
      ok: false,
      json: async () => ({ error: "invalid_grant" }),
    })) as unknown as typeof fetch;
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useAuth(), { wrapper: AuthProvider });

    act(() => {
      result.current.signInWithOidcTokens(token, "rt1");
    });
    expect(result.current.session?.token).toBe(token);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
      await Promise.resolve();
    });

    expect(result.current.refreshError).toBe("Sitzung konnte nicht verlängert werden. Bitte erneut anmelden.");
    expect(result.current.session?.token).toBe(token);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000);
      await Promise.resolve();
    });

    expect(result.current.refreshError).toBeNull();
    expect(result.current.session).toBeNull();
  });
});
