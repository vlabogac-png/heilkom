import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { MessageSquareText, Settings, Users, ShieldAlert, FileSearch2, ShieldCheck, X } from "lucide-react";
import { useAuth } from "../../auth/AuthContext";
import { apiClient } from "../../api/client";
import { BrandLogo } from "../branding/BrandLogo";
import { hasPermission } from "../../permissions";
import { cn } from "../../lib/utils";
import { useAutoLogout } from "../../hooks/useAutoLogout";
import { applyBranding, BRANDING_UPDATED_EVENT, DEFAULT_BRANDING, type BrandingTokens } from "../../branding/theme";
import { useThemeMode } from "../../hooks/useThemeMode";
import { useSessionTimeout } from "../../hooks/useSessionTimeout";
import { useProtectedObjectUrl } from "../../hooks/useProtectedObjectUrl";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  cn(
    "text-sm text-muted-foreground hover:text-foreground transition-colors",
    isActive && "text-foreground font-semibold"
  );

export const AppShell = () => {
  const { session, signOut, refreshError, dismissRefreshError } = useAuth();
  const location = useLocation();
  const [tenantLogoUrl, setTenantLogoUrl] = useState<string | null>(null);
  const tenantLogoImageUrl = useProtectedObjectUrl(tenantLogoUrl, session?.token);

  const settingsScope = useMemo(() => {
    if (!session) {
      return "anonymous";
    }
    return `${session.tenantId}:${session.actorId}`;
  }, [session]);

  const { timeoutMs } = useSessionTimeout(settingsScope);
  useThemeMode(settingsScope);
  const { warningActive, secondsRemaining } = useAutoLogout({
    onLogout: signOut,
    timeoutMs: timeoutMs > 0 ? timeoutMs : 15 * 60 * 1000,
    warningMs: 60 * 1000,
    enabled: Boolean(session) && timeoutMs > 0,
  });

  useEffect(() => {
    if (!session) {
      setTenantLogoUrl(null);
      return;
    }
    applyBranding({
      primary: DEFAULT_BRANDING.primary,
      accent: DEFAULT_BRANDING.accent,
      logo: "none",
    });
    setTenantLogoUrl(null);
    void (async () => {
      try {
        const branding = await apiClient.getTenantBranding(session.token);
        applyBranding({
          primary: branding.primaryColor ?? DEFAULT_BRANDING.primary,
          accent: branding.accentColor ?? DEFAULT_BRANDING.accent,
          logo: branding.logoUrl ?? "none",
        });
        setTenantLogoUrl(branding.logoUrl ?? null);
      } catch {
        // Keep default branding when backend branding is unavailable.
      }
    })();
  }, [session]);

  useEffect(() => {
    const handleBrandingUpdated = (event: Event) => {
      const detail = (event as CustomEvent<BrandingTokens>).detail;
      if (!detail) {
        return;
      }
      setTenantLogoUrl(detail.logo && detail.logo !== "none" ? detail.logo : null);
    };
    window.addEventListener(BRANDING_UPDATED_EVENT, handleBrandingUpdated as EventListener);
    return () => {
      window.removeEventListener(BRANDING_UPDATED_EVENT, handleBrandingUpdated as EventListener);
    };
  }, []);

  if (!session) return null;

  const navItems = [
    { to: "/app/chat", label: "Chat", icon: MessageSquareText, visible: true },
    { to: "/app/settings", label: "Einstellungen", icon: Settings, visible: true },
    { to: "/app/patients", label: "Patienten", icon: Users, visible: hasPermission(session, "invitations:manage") },
    {
      to: "/app/compliance/tasks",
      label: "Compliance",
      icon: ShieldAlert,
      visible: hasPermission(session, "compliance:view"),
    },
    { to: "/app/compliance/dsar", label: "DSAR", icon: FileSearch2, visible: hasPermission(session, "dsar:view") },
    { to: "/app/security/incidents", label: "Sicherheit", icon: ShieldCheck, visible: hasPermission(session, "compliance:view") },
  ].filter((item) => item.visible);

  const sessionBanner = (refreshError || warningActive) && (
    <div className="fixed left-1/2 top-3 z-[60] w-[calc(100%-1.5rem)] max-w-2xl -translate-x-1/2 space-y-2">
      {refreshError && (
        <div className="flex items-start justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive shadow-sm">
          <div>
            <p className="font-medium">{refreshError}</p>
            <p className="text-[11px] text-destructive/80">Code: session_refresh_failed</p>
          </div>
          <button
            type="button"
            className="rounded-md p-1 hover:bg-destructive/15"
            onClick={dismissRefreshError}
            aria-label="Hinweis schließen"
          >
            <X size={14} />
          </button>
        </div>
      )}
      {warningActive && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-800 shadow-sm">
          Sitzung endet bei Inaktivität in {secondsRemaining ?? 0}s.
        </div>
      )}
    </div>
  );

  // ChatPage manages its own full-height layout with sidebar
  const isChatRoute = location.pathname === "/app/chat" || location.pathname === "/app";

  if (isChatRoute) {
    return (
      <>
        {sessionBanner}
        <Outlet />
      </>
    );
  }

  // Other pages (Patients, Compliance) get a standard centered layout
  return (
    <div className="min-h-screen bg-background">
      {sessionBanner}
      <header className="border-b bg-card/80 px-6 py-3">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <Link
            to="/app/chat"
            className="min-w-0 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="Zurück zum Chat"
            title="Zum Chat"
          >
            <BrandLogo logoUrl={tenantLogoImageUrl} loading={Boolean(tenantLogoUrl && !tenantLogoImageUrl)} size="sm" />
          </Link>
          <nav className="hidden items-center gap-4 text-sm sm:flex">
            {navItems.map((item) => (
              <NavLink key={item.to} to={item.to} className={navLinkClass}>
                {item.label}
              </NavLink>
            ))}
            <button
              onClick={signOut}
              className="rounded-lg border px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
            >
              Abmelden
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl p-6 pb-24 sm:pb-6">
        <Outlet />
      </main>
      <footer className="hidden sm:block border-t border-border/60 bg-card/50 px-6 py-3">
        <div className="mx-auto max-w-5xl flex items-center justify-center gap-6 text-xs text-muted-foreground">
          <Link to="/privacy" className="hover:text-foreground transition-colors">Datenschutz</Link>
          <Link to="/data-rights" className="hover:text-foreground transition-colors">Betroffenenrechte</Link>
          <Link to="/imprint" className="hover:text-foreground transition-colors">Impressum</Link>
        </div>
      </footer>
      <nav className="mobile-bottom-nav fixed bottom-0 left-0 right-0 z-40 border-t border-border/80 bg-card/95 px-2 py-2 backdrop-blur sm:hidden">
        <div className="mx-auto flex max-w-5xl items-center justify-around gap-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "flex min-w-0 flex-1 flex-col items-center gap-1 rounded-lg px-1 py-1 text-[11px] text-muted-foreground transition-colors",
                    isActive && "bg-muted text-foreground"
                  )
                }
              >
                <Icon size={16} />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </div>
      </nav>
    </div>
  );
};
