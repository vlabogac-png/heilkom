import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { refreshAccessToken } from "./oidc";
import { parseAuthSession } from "../utils/jwt";
import type { AuthSession } from "../types/domain";

type AuthContextValue = {
  session: AuthSession | null;
  refreshError: string | null;
  signInWithToken: (token: string) => void;
  signInWithLocalTokens: (accessToken: string, refreshToken?: string) => void;
  signInWithOidcTokens: (accessToken: string, refreshToken?: string) => void;
  updateSessionProfile: (partial: Partial<Pick<AuthSession, "displayName" | "avatarUrl" | "authMethod" | "sessionId">>) => void;
  dismissRefreshError: () => void;
  signOut: () => void;
};

type RefreshMode = "local" | "oidc" | null;

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider = ({ children, initialSession }: { children: React.ReactNode; initialSession?: AuthSession | null }) => {
  const [session, setSession] = useState<AuthSession | null>(initialSession ?? null);
  const [refreshToken, setRefreshToken] = useState<string | null>(null);
  const [refreshMode, setRefreshMode] = useState<RefreshMode>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  // Avoid stale closures in timeout callback (important in tests and edge cases).
  const refreshTokenRef = useRef<string | null>(null);
  const refreshModeRef = useRef<RefreshMode>(null);
  const expiryTimerRef = useRef<number | null>(null);
  const delayedLogoutTimerRef = useRef<number | null>(null);
  const MAX_TIMEOUT_MS = 2_147_483_647;

  const clearExpiryTimer = () => {
    if (expiryTimerRef.current !== null) {
      window.clearTimeout(expiryTimerRef.current);
      expiryTimerRef.current = null;
    }
  };

  const clearDelayedLogoutTimer = () => {
    if (delayedLogoutTimerRef.current !== null) {
      window.clearTimeout(delayedLogoutTimerRef.current);
      delayedLogoutTimerRef.current = null;
    }
  };

  const resetAuthState = () => {
    setSession(null);
    setRefreshToken(null);
    setRefreshMode(null);
    refreshTokenRef.current = null;
    refreshModeRef.current = null;
  };

  useEffect(() => {
    clearExpiryTimer();
    if (!session) {
      clearDelayedLogoutTimer();
      setRefreshError(null);
      resetAuthState();
      return;
    }

    const msUntilExpiry = session.exp * 1000 - Date.now();
    const msUntilAction = Math.max(0, msUntilExpiry - 60_000);
    const delay = Math.min(MAX_TIMEOUT_MS, msUntilAction);

    expiryTimerRef.current = window.setTimeout(() => {
      void (async () => {
        // Best-effort refresh: only if we have a refresh token (OIDC). Dev token sessions will just end.
        const rt = refreshTokenRef.current;
        const mode = refreshModeRef.current;
        if (!rt) {
          resetAuthState();
          setRefreshError(null);
          return;
        }
        try {
          const result =
            mode === "local"
              ? await apiClient.authRefresh({ refreshToken: rt })
              : await (async () => {
                  const config = await apiClient.getAuthConfig();
                  return refreshAccessToken(config, rt);
                })();
          const nextSession = parseAuthSession(result.accessToken);
          setSession(nextSession);
          setRefreshError(null);
          clearDelayedLogoutTimer();
          if (result.refreshToken) {
            refreshTokenRef.current = result.refreshToken;
            setRefreshToken(result.refreshToken);
          }
        } catch {
          setRefreshError("Sitzung konnte nicht verlängert werden. Bitte erneut anmelden.");
          clearDelayedLogoutTimer();
          delayedLogoutTimerRef.current = window.setTimeout(() => {
            setRefreshError(null);
            resetAuthState();
          }, 5000);
        }
      })();
    }, delay);

    return () => {
      clearExpiryTimer();
    };
  }, [session, refreshToken, refreshMode]);

  useEffect(
    () => () => {
      clearExpiryTimer();
      clearDelayedLogoutTimer();
    },
    []
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      refreshError,
      signInWithToken: (token: string) => {
        const next = parseAuthSession(token);
        clearDelayedLogoutTimer();
        setSession(next);
        setRefreshError(null);
        setRefreshToken(null);
        setRefreshMode(null);
        refreshTokenRef.current = null;
        refreshModeRef.current = null;
      },
      signInWithLocalTokens: (accessToken: string, nextRefreshToken?: string) => {
        const next = parseAuthSession(accessToken);
        clearDelayedLogoutTimer();
        setSession(next);
        setRefreshError(null);
        const rt = nextRefreshToken ?? null;
        refreshTokenRef.current = rt;
        refreshModeRef.current = rt ? "local" : null;
        setRefreshToken(rt);
        setRefreshMode(rt ? "local" : null);
      },
      signInWithOidcTokens: (accessToken: string, nextRefreshToken?: string) => {
        const next = parseAuthSession(accessToken);
        clearDelayedLogoutTimer();
        setSession(next);
        setRefreshError(null);
        const rt = nextRefreshToken ?? null;
        refreshTokenRef.current = rt;
        refreshModeRef.current = rt ? "oidc" : null;
        setRefreshToken(rt);
        setRefreshMode(rt ? "oidc" : null);
      },
      updateSessionProfile: (partial) => {
        if (!partial || Object.keys(partial).length === 0) {
          return;
        }
        setSession((current) => {
          if (!current) {
            return current;
          }
          return {
            ...current,
            ...partial,
          };
        });
      },
      dismissRefreshError: () => {
        setRefreshError(null);
      },
      signOut: () => {
        clearDelayedLogoutTimer();
        setRefreshError(null);
        resetAuthState();
      }
    }),
    [session, refreshError]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = (): AuthContextValue => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("AuthContext fehlt");
  }
  return context;
};
