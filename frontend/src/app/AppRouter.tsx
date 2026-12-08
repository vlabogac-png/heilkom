import { Suspense, lazy, type ComponentType } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { RequireAuth, RequirePermission } from "../components/RouteGuards";
import { LoginTokenPage } from "../pages/LoginTokenPage";
import { LoginPage } from "../pages/LoginPage";
import { AuthCallbackPage } from "../pages/AuthCallbackPage";
import { RegisterInvitationPage } from "../pages/RegisterInvitationPage";
import { PrivacyPolicyPage } from "../pages/PrivacyPolicyPage";
import { DataRightsPage } from "../pages/DataRightsPage";
import { ImprintPage } from "../pages/ImprintPage";

const LAZY_RELOAD_KEY = "heilkom:lazy-reload";

const isRecoverableLazyImportError = (error: unknown): boolean => {
  const message = error instanceof Error ? error.message : String(error ?? "");
  return (
    message.includes("Failed to fetch dynamically imported module") ||
    message.includes("Importing a module script failed") ||
    message.includes("Unexpected token '<'")
  );
};

const lazyPage = <TModule,>(
  loader: () => Promise<TModule>,
  selector: (mod: TModule) => { default: ComponentType }
) =>
  lazy(async () => {
    try {
      const mod = await loader();
      if (typeof window !== "undefined") {
        window.sessionStorage.removeItem(LAZY_RELOAD_KEY);
      }
      return selector(mod);
    } catch (error) {
      if (
        typeof window !== "undefined" &&
        isRecoverableLazyImportError(error) &&
        !window.sessionStorage.getItem(LAZY_RELOAD_KEY)
      ) {
        window.sessionStorage.setItem(LAZY_RELOAD_KEY, "1");
        window.location.reload();
      }
      throw error;
    }
  });

const ChatPage = lazyPage(() => import("../pages/ChatPage"), (mod) => ({ default: mod.ChatPage }));
const ComplianceTasksPage = lazyPage(
  () => import("../pages/ComplianceTasksPage"),
  (mod) => ({ default: mod.ComplianceTasksPage })
);
const ComplianceDsarPage = lazyPage(
  () => import("../pages/ComplianceDsarPage"),
  (mod) => ({ default: mod.ComplianceDsarPage })
);
const PatientsPage = lazyPage(() => import("../pages/PatientsPage"), (mod) => ({ default: mod.PatientsPage }));
const SettingsPage = lazyPage(() => import("../pages/SettingsPage"), (mod) => ({ default: mod.SettingsPage }));
const SecurityIncidentsPage = lazyPage(
  () => import("../pages/SecurityIncidentsPage"),
  (mod) => ({ default: mod.SecurityIncidentsPage })
);

const devTokenLoginEnabled = (): boolean =>
  Boolean(import.meta.env.DEV) || import.meta.env.VITE_DEV_TOKEN_LOGIN === "true";

export const AppRouter = () => {
  const { session } = useAuth();
  const loadingFallback = (
    <div className="flex min-h-[280px] items-center justify-center text-sm text-muted-foreground">Lade Ansicht…</div>
  );

  return (
    <Routes>
      <Route path="/" element={<Navigate to={session ? "/app/chat" : "/login"} replace />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterInvitationPage />} />
      <Route path="/auth/callback" element={<AuthCallbackPage />} />
      <Route path="/privacy" element={<PrivacyPolicyPage />} />
      <Route path="/data-rights" element={<DataRightsPage />} />
      <Route path="/imprint" element={<ImprintPage />} />
      {devTokenLoginEnabled() && <Route path="/login-token" element={<LoginTokenPage />} />}
      <Route
        path="/app"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<Navigate to="chat" replace />} />
        <Route
          path="chat"
          element={(
            <Suspense fallback={loadingFallback}>
              <ChatPage />
            </Suspense>
          )}
        />
        <Route
          path="patients"
          element={
            <RequirePermission permission="invitations:manage">
              <Suspense fallback={loadingFallback}>
                <PatientsPage />
              </Suspense>
            </RequirePermission>
          }
        />
        <Route
          path="settings"
          element={(
            <Suspense fallback={loadingFallback}>
              <SettingsPage />
            </Suspense>
          )}
        />
        <Route
          path="compliance/tasks"
          element={
            <RequirePermission permission="compliance:view">
              <Suspense fallback={loadingFallback}>
                <ComplianceTasksPage />
              </Suspense>
            </RequirePermission>
          }
        />
        <Route
          path="compliance/dsar"
          element={
            <RequirePermission permission="dsar:view">
              <Suspense fallback={loadingFallback}>
                <ComplianceDsarPage />
              </Suspense>
            </RequirePermission>
          }
        />
        <Route
          path="security/incidents"
          element={
            <RequirePermission permission="compliance:view">
              <Suspense fallback={loadingFallback}>
                <SecurityIncidentsPage />
              </Suspense>
            </RequirePermission>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
};
