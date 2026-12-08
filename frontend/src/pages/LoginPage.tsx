import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Link } from "react-router-dom";
import { apiClient } from "../api/client";
import { buildAuthorizeUrl, createPkceState } from "../auth/oidc";
import { useAuth } from "../auth/AuthContext";
import type { AuthConfig } from "../types/domain";
import { BrandLogo } from "../components/branding/BrandLogo";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { toFriendlyError, type FriendlyError } from "../utils/errorMessages";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

const OIDC_FLOW_KEY = "heilkom.oidc.flow";
const LOGIN_EMAIL_KEY = "heilkom.login.email";

export const LoginPage = () => {
  const { signInWithLocalTokens } = useAuth();
  const navigate = useNavigate();
  useDocumentTitle("Login");
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [step, setStep] = useState<"credentials" | "link-sent" | "verifying" | "verified">("credentials");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<FriendlyError | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const hashParams = new URLSearchParams(window.location.hash.startsWith("#") ? window.location.hash.slice(1) : window.location.hash);
    const searchParams = new URLSearchParams(window.location.search);
    const prefillCode = (hashParams.get("code") || searchParams.get("code") || "").trim();
    const prefillEmail = (hashParams.get("email") || searchParams.get("email") || "").trim();
    const storedEmail = sessionStorage.getItem(LOGIN_EMAIL_KEY) || "";
    if (prefillEmail) {
      setEmail(prefillEmail);
      sessionStorage.setItem(LOGIN_EMAIL_KEY, prefillEmail);
    } else if (storedEmail) {
      setEmail(storedEmail);
    }
    if (prefillCode && prefillEmail) {
      setCode(prefillCode);
      setStep("verifying");
    }
    if (prefillCode || prefillEmail) {
      window.history.replaceState({}, document.title, window.location.pathname);
    }
  }, []);

  useEffect(() => {
    void apiClient
      .getAuthConfig()
      .then((next) => setConfig(next))
      .catch((exc: unknown) => {
        setError(
          toFriendlyError(exc, {
            fallback: "Anmeldekonfiguration konnte nicht geladen werden.",
            requestFailedMessage: "Anmeldeservice derzeit nicht erreichbar.",
          })
        );
      });
  }, []);

  const startLogin = async () => {
    if (!config) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const flow = await createPkceState();
      sessionStorage.setItem(OIDC_FLOW_KEY, JSON.stringify(flow));
      const url = await buildAuthorizeUrl(config, flow);
      window.location.assign(url);
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "OIDC-Anmeldung konnte nicht gestartet werden.",
          requestFailedMessage: "OIDC-Server derzeit nicht erreichbar.",
        })
      );
      setBusy(false);
    }
  };

  const sendMagicLink = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await apiClient.authLogin({ email: email.trim(), password });
      if (result.step !== "code_sent") {
        throw new Error("auth_step_failed");
      }
      sessionStorage.setItem(LOGIN_EMAIL_KEY, email.trim());
      setStep("link-sent");
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Anmeldung fehlgeschlagen.",
          forbiddenMessage: "Für diese Anmeldung fehlt die Berechtigung.",
          requestFailedMessage: "Verbindung zum Anmeldeservice fehlgeschlagen.",
        })
      );
    } finally {
      setBusy(false);
    }
  };

  const submitCredentials = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    await sendMagicLink();
  };

  useEffect(() => {
    if (step !== "verifying" || !code || !email.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    void apiClient
      .authVerifyCode({ email: email.trim(), code: code.trim() })
      .then((result) => {
        signInWithLocalTokens(result.accessToken, result.refreshToken);
        setStep("verified");
      })
      .catch((exc) => {
        setError(
          toFriendlyError(exc, {
            fallback: "Login-Link ist ungültig oder abgelaufen.",
            requestFailedMessage: "Verifikation derzeit nicht erreichbar.",
          })
        );
        setStep("credentials");
      })
      .finally(() => setBusy(false));
  }, [step, code, email, navigate, signInWithLocalTokens]);

  const devTokenEnabled = Boolean(import.meta.env.DEV) || import.meta.env.VITE_DEV_TOKEN_LOGIN === "true";
  const showDevToken = devTokenEnabled && Boolean(config?.devTokenLogin);
  const showOidcLogin = config?.provider === "keycloak" || config?.provider === "oidc";

  return (
    <div className="grid min-h-[var(--app-height)] place-items-center p-4 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
        <Card className="w-full max-w-lg">
          <CardHeader className="text-center">
          <BrandLogo size="lg" className="mx-auto mb-3" />
          <CardTitle className="text-2xl">Login</CardTitle>
          <CardDescription>
            {step === "credentials"
              ? "Melden Sie sich mit E-Mail und Passwort an. Wir senden Ihnen anschließend einen Login-Link."
              : step === "verifying"
                ? "Login-Link wird geprüft…"
                : step === "verified"
                  ? "Anmeldung erfolgreich."
                  : "Wir haben Ihnen einen Login-Link per E-Mail gesendet."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && (
            <div className="rounded-md border border-destructive/25 bg-destructive/10 px-3 py-2">
              <p className="text-sm font-medium text-destructive">{error.message}</p>
            </div>
          )}
          {step === "credentials" ? (
            <form className="space-y-3" onSubmit={(event) => void submitCredentials(event)}>
              <Input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
                placeholder="E-Mail"
                required
              />
              <Input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                placeholder="Passwort"
                required
              />
              <Button type="submit" disabled={busy || !email.trim() || !password}>
                {busy ? "Anmeldung läuft…" : "Anmelden"}
              </Button>
            </form>
          ) : step === "verified" ? (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">Sie sind jetzt angemeldet.</p>
              <Button type="button" onClick={() => navigate("/app/chat", { replace: true })}>
                Chat öffnen
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              <Input value={email} readOnly disabled />
              <p className="text-sm text-muted-foreground">
                Öffnen Sie den Link in der E-Mail, um die Anmeldung abzuschließen.
              </p>
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => setStep("credentials")} disabled={busy}>
                  Zurück
                </Button>
                <Button type="button" onClick={() => void sendMagicLink()} disabled={busy || !email.trim() || !password}>
                  {busy ? "Sende Link…" : "Link erneut senden"}
                </Button>
              </div>
            </div>
          )}
          {showOidcLogin && (
            <Button
              type="button"
              variant="outline"
              onClick={() => void startLogin()}
              disabled={!config || busy}
              className="w-full md:w-auto"
            >
              Mit Keycloak anmelden
            </Button>
          )}
          {showDevToken && (
            <p className="text-sm text-muted-foreground">
              Entwicklung: <Link className="underline" to="/login-token">Token-Login öffnen</Link>
            </p>
          )}
          <div className="mt-2 flex items-center justify-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-4 py-2">
            <div className="h-2 w-2 rounded-full bg-emerald-500" />
            <span className="text-xs font-medium text-emerald-700">DSGVO-konform · Ende-zu-Ende verschlüsselt</span>
          </div>
        </CardContent>
      </Card>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <Link to="/privacy" className="hover:text-foreground transition-colors">Datenschutz</Link>
        <Link to="/data-rights" className="hover:text-foreground transition-colors">Betroffenenrechte</Link>
        <Link to="/imprint" className="hover:text-foreground transition-colors">Impressum</Link>
      </div>
    </div>
  );
};

export { OIDC_FLOW_KEY };
