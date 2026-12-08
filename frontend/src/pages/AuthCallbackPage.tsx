import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { exchangeCodeForToken } from "../auth/oidc";
import { useAuth } from "../auth/AuthContext";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { OIDC_FLOW_KEY } from "./LoginPage";

type StoredFlow = {
  state: string;
  verifier: string;
};

export const AuthCallbackPage = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { signInWithOidcTokens } = useAuth();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const code = searchParams.get("code");
    const state = searchParams.get("state");
    if (!code || !state) {
      setError("missing_oidc_callback_params");
      return;
    }

    const raw = sessionStorage.getItem(OIDC_FLOW_KEY);
    if (!raw) {
      setError("missing_oidc_flow_state");
      return;
    }

    let flow: StoredFlow;
    try {
      flow = JSON.parse(raw) as StoredFlow;
    } catch {
      setError("invalid_oidc_flow_state");
      return;
    }
    if (flow.state !== state || !flow.verifier) {
      setError("invalid_oidc_state");
      return;
    }

    void (async () => {
      try {
        const config = await apiClient.getAuthConfig();
        const { accessToken, refreshToken } = await exchangeCodeForToken(config, code, flow.verifier);
        signInWithOidcTokens(accessToken, refreshToken);
        sessionStorage.removeItem(OIDC_FLOW_KEY);
        navigate("/app/chat", { replace: true });
      } catch (exc) {
        setError(exc instanceof Error ? exc.message : "oidc_callback_failed");
      }
    })();
  }, [navigate, searchParams, signInWithOidcTokens]);

  return (
    <div className="grid min-h-[var(--app-height)] place-items-center p-4 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <CardTitle>Anmeldung wird abgeschlossen</CardTitle>
          <CardDescription>Bitte warten…</CardDescription>
        </CardHeader>
        <CardContent>
          {error ? (
            <p className="text-sm font-medium text-destructive">{error}</p>
          ) : (
            <p className="text-sm text-muted-foreground">Token wird validiert und Sitzung erstellt.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
