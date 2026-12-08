import { FormEvent, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { parseAuthSession } from "../utils/jwt";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Textarea } from "../components/ui/textarea";
import { Button } from "../components/ui/button";

export const LoginTokenPage = () => {
  const { signInWithToken } = useAuth();
  const navigate = useNavigate();
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);

  const preview = useMemo(() => {
    if (!token.trim()) {
      return null;
    }
    try {
      return parseAuthSession(token.trim());
    } catch (exc) {
      return { error: exc instanceof Error ? exc.message : "Token ungültig" };
    }
  }, [token]);

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      signInWithToken(token.trim());
      setError(null);
      navigate("/app/chat", { replace: true });
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Anmeldung fehlgeschlagen");
    }
  };

  return (
    <div className="grid min-h-[var(--app-height)] place-items-center p-4 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <form className="w-full max-w-3xl" onSubmit={onSubmit}>
        <Card>
          <CardHeader>
            <CardTitle>Token-Anmeldung (Dev)</CardTitle>
            <CardDescription>JWT einfügen. Signaturprüfung erfolgt im Backend.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Textarea
              rows={8}
              value={token}
              onChange={(event) => setToken(event.target.value)}
              placeholder="Bearer-Token ohne Prefix"
              aria-label="JWT Token"
            />
            {preview && "error" in preview && <p className="text-sm font-medium text-destructive">{preview.error}</p>}
            {error && <p className="text-sm font-medium text-destructive">{error}</p>}
            {preview && !("error" in preview) && (
              <div className="rounded-md border bg-muted/35 p-4 text-sm">
                <p>Tenant: {preview.tenantId}</p>
                <p>Akteur: {preview.actorId}</p>
                <p>Rolle: {preview.role}</p>
                <p>Zweck: {preview.purpose}</p>
                <p>Ablauf: {new Date(preview.exp * 1000).toLocaleString("de-DE")}</p>
              </div>
            )}
            <Button type="submit" disabled={!preview || "error" in preview}>
              Sitzung starten
            </Button>
          </CardContent>
        </Card>
      </form>
    </div>
  );
};
