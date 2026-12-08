import { FormEvent, useEffect, useMemo, useState } from "react";
import { ApiClientError, apiClient } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { Invitation, InvitationStatus } from "../types/domain";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Badge } from "../components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { toFriendlyError, type FriendlyError } from "../utils/errorMessages";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

const INVITATION_STATUS_LABELS: Record<InvitationStatus, string> = {
  OPEN: "Offen",
  ACCEPTED: "Angenommen",
  REVOKED: "Widerrufen",
  EXPIRED: "Abgelaufen",
};

const formatDate = (value: string | null | undefined): string => {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString("de-DE");
};

const getTodayIsoDate = (): string => {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
};

export const PatientsPage = () => {
  const { session } = useAuth();
  useDocumentTitle("Patienten");
  if (!session) {
    return null;
  }

  const [statusFilter, setStatusFilter] = useState<InvitationStatus>("OPEN");
  const [items, setItems] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [expiresInDays, setExpiresInDays] = useState<"3" | "7" | "14" | "30">("7");
  const [error, setError] = useState<FriendlyError | null>(null);
  const [busy, setBusy] = useState(false);
  const [copiedInvitationId, setCopiedInvitationId] = useState<string | null>(null);
  const invitationDate = useMemo(() => getTodayIsoDate(), []);

  const loadInvitations = async () => {
    try {
      const result = await apiClient.listInvitations(session.token, { limit: 200 });
      setItems(result);
      setError(null);
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Einladungen konnten nicht geladen werden.",
          forbiddenMessage: "Kein Zugriff auf die Einladungsliste.",
          requestFailedMessage: "Server derzeit nicht erreichbar.",
        })
      );
    }
  };

  useEffect(() => {
    void loadInvitations();
  }, []);

  const createInvitation = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
        await apiClient.createInvitation(session.token, {
          patientEmail: email.trim(),
          patientDisplayName: `${firstName.trim()} ${lastName.trim()}`.trim() || undefined,
          firstName: firstName.trim(),
          lastName: lastName.trim(),
          birthDate: invitationDate,
          expiresInDays: Number(expiresInDays)
        });
      setEmail("");
      setFirstName("");
      setLastName("");
      setExpiresInDays("7");
      await loadInvitations();
    } catch (exc) {
      if (exc instanceof ApiClientError && exc.code === "email_delivery_failed") {
        setError({
          message: "E-Mail konnte nicht zugestellt werden. Bitte Versandkonfiguration prüfen.",
          code: exc.code,
          status: exc.status,
        });
        return;
      }
      setError(
        toFriendlyError(exc, {
          fallback: "Einladung konnte nicht erstellt werden.",
          forbiddenMessage: "Sie dürfen keine Einladungen erstellen.",
          requestFailedMessage: "Einladung konnte wegen Verbindungsproblemen nicht erstellt werden.",
        })
      );
    } finally {
      setBusy(false);
    }
  };

  const revokeInvitation = async (invitationId: string) => {
    setBusy(true);
    setError(null);
    try {
      await apiClient.revokeInvitation(session.token, invitationId);
      await loadInvitations();
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Einladung konnte nicht widerrufen werden.",
          forbiddenMessage: "Sie dürfen diese Einladung nicht widerrufen.",
          requestFailedMessage: "Widerruf derzeit nicht möglich (Verbindungsproblem).",
        })
      );
    } finally {
      setBusy(false);
    }
  };

  const openItems = useMemo(() => items.filter((item) => item.status === "OPEN"), [items]);
  const acceptedItems = useMemo(() => items.filter((item) => item.status === "ACCEPTED"), [items]);
  const revokedItems = useMemo(() => items.filter((item) => item.status === "REVOKED"), [items]);
  const expiredItems = useMemo(() => items.filter((item) => item.status === "EXPIRED"), [items]);

  const copyInvite = async (invitationId: string) => {
    if (typeof navigator === "undefined" || !navigator.clipboard) {
      return;
    }
    try {
      const payload = await apiClient.issueInvitationLink(session.token, invitationId);
      await navigator.clipboard.writeText(payload.inviteUrl);
      setCopiedInvitationId(invitationId);
      window.setTimeout(() => {
        setCopiedInvitationId((current) => (current === invitationId ? null : current));
      }, 1800);
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Link konnte nicht erzeugt werden.",
          forbiddenMessage: "Sie dürfen für diese Einladung keinen Link erzeugen.",
          requestFailedMessage: "Link konnte wegen Verbindungsproblemen nicht erzeugt werden.",
        })
      );
    }
  };

  return (
    <section className="space-y-4">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle>Patienten-Einladungen</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="grid gap-3 md:grid-cols-2 md:items-end" onSubmit={createInvitation}>
            <Input
              value={firstName}
              onChange={(event) => setFirstName(event.target.value)}
              placeholder="Vorname"
              aria-label="Vorname"
              required
            />
            <Input
              value={lastName}
              onChange={(event) => setLastName(event.target.value)}
              placeholder="Nachname"
              aria-label="Nachname"
              required
            />
            <Input
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="patient@example.org"
              aria-label="Patient E-Mail"
              required
              type="email"
            />
            <label className="flex flex-col text-sm">
              <select
                value={expiresInDays}
                onChange={(event) => setExpiresInDays(event.target.value as "3" | "7" | "14" | "30")}
                aria-label="Gültigkeit in Tagen"
                className="h-10 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="3">3 Tage</option>
                <option value="7">7 Tage</option>
                <option value="14">14 Tage</option>
                <option value="30">30 Tage</option>
              </select>
            </label>
            <div className="md:col-span-2 flex w-full justify-stretch md:justify-end pt-1">
              <Button type="submit" disabled={busy} className="w-full md:w-auto md:min-w-[220px]">
                Einladung erstellen
              </Button>
            </div>
          </form>
          {error && (
            <div className="mt-3 rounded-md border border-destructive/25 bg-destructive/10 px-3 py-2">
              <p className="text-sm font-medium text-destructive">{error.message}</p>
              {error.code && <p className="mt-0.5 text-[11px] text-destructive/80">Code: {error.code}</p>}
            </div>
          )}
        </CardContent>
      </Card>

      <Tabs
        value={statusFilter}
        onValueChange={(value) => setStatusFilter(value as InvitationStatus)}
        className="space-y-3"
      >
        <TabsList>
          <TabsTrigger value="OPEN">Offen ({openItems.length})</TabsTrigger>
          <TabsTrigger value="ACCEPTED">Angenommen ({acceptedItems.length})</TabsTrigger>
          <TabsTrigger value="REVOKED">Widerrufen ({revokedItems.length})</TabsTrigger>
          <TabsTrigger value="EXPIRED">Abgelaufen ({expiredItems.length})</TabsTrigger>
        </TabsList>

        {(["OPEN", "ACCEPTED", "REVOKED", "EXPIRED"] as InvitationStatus[]).map((status) => {
          const tabItems = items.filter((item) => item.status === status);
          return (
            <TabsContent key={status} value={status} className="space-y-2">
              {tabItems.length === 0 && <p className="text-sm text-muted-foreground">Keine Einträge.</p>}
              {tabItems.length > 0 && (
                <div className="overflow-hidden rounded-xl border border-border/70 bg-card">
                  {tabItems.map((item) => (
                    <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 px-3.5 py-3 last:border-b-0">
                      <div className="min-w-0 space-y-0.5">
                        <p className="truncate text-sm font-semibold text-foreground">
                          {item.firstName && item.lastName
                            ? `${item.firstName} ${item.lastName}`
                            : (item.patientDisplayName || item.patientEmail)}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          Erstellt: {formatDate(item.createdAt)} · Ablauf: {formatDate(item.expiresAt)}
                        </p>
                        <p className="text-xs text-muted-foreground">{item.patientEmail}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge
                          variant={item.status === "OPEN" ? "default" : item.status === "EXPIRED" ? "destructive" : "secondary"}
                          className="text-[11px]"
                        >
                          {INVITATION_STATUS_LABELS[item.status]}
                        </Badge>
                        {item.status === "OPEN" && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="h-8 px-2.5 text-xs"
                            onClick={() => void copyInvite(item.id)}
                          >
                            {copiedInvitationId === item.id ? "Kopiert!" : "Link kopieren"}
                          </Button>
                        )}
                        {item.mailSent === false && (
                          <Badge variant="destructive" className="text-[11px]">
                            Mail fehlgeschlagen
                          </Badge>
                        )}
                        {item.deliveryStatus === "FAILED" && (
                          <Badge variant="destructive" className="text-[11px]">
                            Zustellung fehlgeschlagen
                          </Badge>
                        )}
                        {item.status === "OPEN" && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="h-8 px-2.5 text-xs"
                            onClick={() => void revokeInvitation(item.id)}
                            disabled={busy}
                          >
                            Widerrufen
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </TabsContent>
          );
        })}
      </Tabs>
    </section>
  );
};
