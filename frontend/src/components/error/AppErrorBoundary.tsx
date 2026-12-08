import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext";
import { reloadPage } from "../../utils/reload";
import { Button } from "../ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../ui/card";
import { ErrorBoundary } from "./ErrorBoundary";

export const AppErrorBoundary = ({ children }: { children: React.ReactNode }) => {
  const { signOut } = useAuth();
  const navigate = useNavigate();

  const dev = import.meta.env.DEV;

  // Keep fallback stable so ErrorBoundary doesn't re-render unnecessarily.
  const fallback = useMemo(
    () =>
      ({ errorId, error }: { errorId: string; error: Error }) => (
        <div className="min-h-screen grid place-items-center p-4">
          <Card className="w-full max-w-xl">
            <CardHeader>
              <CardTitle>Unerwarteter Fehler</CardTitle>
              <CardDescription>
                Die Anwendung ist leider abgestürzt. Es wurden keine Inhalte (z.B. Nachrichten) in der UI protokolliert.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-md border bg-muted/35 p-3 text-sm text-muted-foreground">
                <p>
                  Fehler-ID: <span className="font-mono">{errorId}</span>
                </p>
                {dev && <p className="mt-2 break-words">Details (DEV): {error.message}</p>}
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Button type="button" onClick={() => reloadPage()}>
                  Neu laden
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    signOut();
                    navigate("/login", { replace: true });
                  }}
                >
                  Sitzung beenden
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      ),
    [dev, navigate, signOut]
  );

  return <ErrorBoundary fallback={fallback}>{children}</ErrorBoundary>;
};
