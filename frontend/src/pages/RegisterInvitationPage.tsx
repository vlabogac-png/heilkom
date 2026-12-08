import { FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { InvitationResolveResponse } from "../types/domain";
import { BrandLogo } from "../components/branding/BrandLogo";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { toFriendlyError, type FriendlyError } from "../utils/errorMessages";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

const WEAK_PASSWORDS = new Set([
  "password",
  "password123",
  "12345678",
  "123456789",
  "1234567890",
  "qwerty123",
  "admin1234",
  "letmein123",
  "welcome123",
  "heilkom123",
]);

const extractTokenFromHash = (value: string): string => {
  const raw = value.startsWith("#") ? value.slice(1) : value;
  if (!raw) {
    return "";
  }
  const params = new URLSearchParams(raw);
  const token = (params.get("t") || "").trim();
  if (token) {
    return token;
  }
  return raw.includes("=") ? "" : raw.trim();
};

const formatExpiry = (value: string): string => {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleString("de-DE");
};

export const RegisterInvitationPage = () => {
  const { signInWithLocalTokens } = useAuth();
  const navigate = useNavigate();
  const token = useMemo(() => extractTokenFromHash(window.location.hash), []);
  useDocumentTitle("Registrierung");

  const [invitation, setInvitation] = useState<InvitationResolveResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [complete, setComplete] = useState(false);
  const [postLoginConversationId, setPostLoginConversationId] = useState<string | null>(null);

  const [password, setPassword] = useState("");
  const [passwordRepeat, setPasswordRepeat] = useState("");
  const [identityConfirmed, setIdentityConfirmed] = useState(false);

  const [error, setError] = useState<FriendlyError | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) {
      setError({ message: "Einladungslink unvollständig.", code: "missing_invite_token" });
      setLoading(false);
      return;
    }
    setLoading(true);
    void apiClient
      .resolvePublicInvitation({ token })
      .then((resolved) => {
        setInvitation(resolved);
        setIdentityConfirmed(false);
        setError(null);
      })
      .catch((exc) => {
        setError(
          toFriendlyError(exc, {
            fallback: "Einladung ist ungültig oder abgelaufen.",
            requestFailedMessage: "Server derzeit nicht erreichbar.",
          })
        );
      })
      .finally(() => setLoading(false));
  }, [token]);

  const submitRegister = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!token) {
      return;
    }
    if (password !== passwordRepeat) {
      setError({ message: "Passwörter stimmen nicht überein.", code: "password_mismatch" });
      return;
    }
    const normalized = password.trim();
    if (normalized.length < 12 || WEAK_PASSWORDS.has(normalized.toLowerCase()) || new Set(normalized).size <= 2) {
      setError({
        message: "Passwort ist zu schwach. Verwenden Sie mindestens 12 Zeichen und keine einfachen Muster.",
        code: "password_too_weak",
      });
      return;
    }
    if (!identityConfirmed) {
      setError({ message: "Bitte bestätigen Sie Vorname und Nachname.", code: "identity_confirmation_required" });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const payload = await apiClient.startInvitationRegistration({
        token,
        newPassword: password,
      });
      signInWithLocalTokens(payload.accessToken, payload.refreshToken);
      setPostLoginConversationId(payload.conversationId ?? null);
      setComplete(true);
      setPassword("");
      setPasswordRepeat("");
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Registrierung konnte nicht abgeschlossen werden.",
          requestFailedMessage: "Server derzeit nicht erreichbar.",
        })
      );
    } finally {
      setBusy(false);
    }
  };

  const fullName = [invitation?.firstName, invitation?.lastName].filter(Boolean).join(" ").trim() || "Patient";
  const confirmationName = [invitation?.firstName, invitation?.lastName].filter(Boolean).join(" ").trim();
  const confirmationText = confirmationName
    ? `Ich bestätige, dass ich ${confirmationName} bin.`
    : "Ich bestätige, dass diese Einladung für mich bestimmt ist.";

  return (
    <div className="grid min-h-[var(--app-height)] place-items-center p-4 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <Card className="w-full max-w-xl">
        <CardHeader className="text-center">
          <BrandLogo size="lg" className="mx-auto mb-3" />
          <CardTitle>Registrierung</CardTitle>
          <CardDescription>
            {loading
              ? "Einladung wird geprüft…"
              : invitation
                ? `Einladung für ${fullName} · gültig bis ${formatExpiry(invitation.expiresAt)}`
                : "Einladung prüfen"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && (
            <div className="rounded-md border border-destructive/25 bg-destructive/10 px-3 py-2">
              <p className="text-sm font-medium text-destructive">{error.message}</p>
              {error.code && <p className="mt-0.5 text-[11px] text-destructive/80">Code: {error.code}</p>}
            </div>
          )}

          {!loading && invitation && !complete && (
            <form className="space-y-3" onSubmit={(event) => void submitRegister(event)}>
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="rounded-lg border border-border/60 bg-muted/30 px-3 py-2 text-sm text-muted-foreground">
                  Vorname: <span className="font-medium text-foreground">{invitation.firstName || "-"}</span>
                </div>
                <div className="rounded-lg border border-border/60 bg-muted/30 px-3 py-2 text-sm text-muted-foreground">
                  Nachname: <span className="font-medium text-foreground">{invitation.lastName || "-"}</span>
                </div>
              </div>
              <label className="flex items-start gap-2 rounded-lg border border-border/60 bg-muted/20 px-3 py-2 text-sm text-foreground">
                <input
                  type="checkbox"
                  className="mt-0.5 h-4 w-4 accent-primary"
                  checked={identityConfirmed}
                  onChange={(event) => setIdentityConfirmed(event.target.checked)}
                  aria-label="Namensbestätigung"
                />
                <span>{confirmationText}</span>
              </label>
              <Input
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                type="password"
                placeholder="Passwort vergeben"
                autoComplete="new-password"
                required
              />
              <Input
                value={passwordRepeat}
                onChange={(event) => setPasswordRepeat(event.target.value)}
                type="password"
                placeholder="Passwort wiederholen"
                autoComplete="new-password"
                required
              />
              <Button type="submit" disabled={busy}>
                {busy ? "Registriere…" : "Registrierung abschließen"}
              </Button>
            </form>
          )}

          {complete && (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">Ihre Registrierung ist abgeschlossen.</p>
              <Button
                type="button"
                onClick={() =>
                  navigate(
                    postLoginConversationId
                      ? `/app/chat?conversation=${encodeURIComponent(postLoginConversationId)}`
                      : "/app/chat",
                    { replace: true }
                  )
                }
              >
                Chat öffnen
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
