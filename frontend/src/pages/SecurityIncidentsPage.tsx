import { useState, useEffect, useCallback } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { ScrollArea } from "../components/ui/scroll-area";
import { useAuth } from "../auth/AuthContext";
import { apiClient } from "../api/client";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { AlertTriangle, Clock } from "lucide-react";
import type { SecurityEvent, BreachIncident } from "../types/domain";

const SEVERITY_COLORS: Record<string, string> = {
  LOW: "bg-gray-100 text-gray-700",
  MEDIUM: "bg-amber-100 text-amber-700",
  HIGH: "bg-orange-100 text-orange-700",
  CRITICAL: "bg-red-100 text-red-700",
};

const STATUS_LABELS: Record<string, string> = {
  DETECTED: "Erkannt",
  INVESTIGATING: "Untersuchung",
  NOTIFIED: "Gemeldet",
  RESOLVED: "Gelöst",
};

const STATUS_COLORS: Record<string, string> = {
  DETECTED: "bg-red-100 text-red-700",
  INVESTIGATING: "bg-amber-100 text-amber-700",
  NOTIFIED: "bg-blue-100 text-blue-700",
  RESOLVED: "bg-green-100 text-green-700",
};

function formatDateTime(iso: string | undefined | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("de-DE");
}

function timeUntilDeadline(deadline: string | undefined | null): string {
  if (!deadline) return "";
  const d = new Date(deadline);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const diffMs = d.getTime() - now.getTime();
  if (diffMs <= 0) return "Überfällig!";
  const hours = Math.floor(diffMs / (1000 * 60 * 60));
  const minutes = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
  if (hours > 24) {
    const days = Math.floor(hours / 24);
    return `${days} Tage`;
  }
  return `${hours}h ${minutes}m`;
}

export function SecurityIncidentsPage() {
  const { session } = useAuth();
  useDocumentTitle("Sicherheits-Events");

  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [incidents, setIncidents] = useState<BreachIncident[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"events" | "incidents">("events");

  const loadEvents = useCallback(async (token: string) => {
    try {
      const data = await apiClient.listSecurityEvents(token, {});
      setEvents(data.items || []);
    } catch (err) {
      console.error("Failed to load security events:", err);
      setError(err instanceof Error ? err.message : "Fehler beim Laden.");
    }
  }, []);

  const loadIncidents = useCallback(async (token: string) => {
    try {
      const data = await apiClient.listBreachIncidents(token, {});
      setIncidents(data.items || []);
    } catch (err) {
      console.error("Failed to load breach incidents:", err);
      setError(err instanceof Error ? err.message : "Fehler beim Laden.");
    }
  }, []);

  useEffect(() => {
    if (!session?.token) return;
    setLoading(true);
    setError(null);
    Promise.all([loadEvents(session.token), loadIncidents(session.token)]).finally(() => setLoading(false));
  }, [session?.token, loadEvents, loadIncidents]);

  if (loading) {
    return (
      <div className="flex min-h-[400px] items-center justify-center">
        <p className="text-muted-foreground">Lade...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-h-[400px] items-center justify-center">
        <p className="text-destructive">{error}</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Sicherheits-Events</h2>
        <div className="flex gap-2">
          <Button
            variant={activeTab === "events" ? "default" : "outline"}
            size="sm"
            onClick={() => setActiveTab("events")}
          >
            Security Events
          </Button>
          <Button
            variant={activeTab === "incidents" ? "default" : "outline"}
            size="sm"
            onClick={() => setActiveTab("incidents")}
          >
            Breach Incidents
          </Button>
        </div>
      </div>

      <ScrollArea className="h-[500px]">
        {activeTab === "events" ? (
          <div className="space-y-4">
            {events.length === 0 ? (
              <p className="text-center text-sm text-muted-foreground py-8">
                Keine Sicherheits-Events protokolliert.
              </p>
            ) : (
              <div className="divide-y">
                {events.map((event) => (
                  <div
                    key={event.id}
                    className="rounded-lg border p-4"
                  >
                    <div className="flex items-center justify-between">
                      <Badge
                        variant="outline"
                        className={SEVERITY_COLORS[event.severity] || "bg-gray-100 text-gray-700"}
                      >
                        {event.severity}
                      </Badge>
                      <span className="text-xs font-mono text-muted-foreground">
                        {event.eventType}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-foreground">
                      {String(event.details?.description ?? "-")}
                    </p>
                    <div className="mt-2 text-xs text-muted-foreground">
                      <p>{formatDateTime(event.createdAt)}</p>
                      {event.ipAddress && <p>IP: {event.ipAddress}</p>}
                      {event.actorId && <p>Actor: {event.actorId}</p>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            {incidents.length === 0 ? (
              <p className="text-center text-sm text-muted-foreground py-8">
                Keine Breach-Vorfälle. Nutzen Sie "Neuen Vorfall", um einen Incident zu erstellen.
              </p>
            ) : (
              incidents.map((incident) => (
                <Card key={incident.id} className="overflow-hidden">
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between">
                      <div className="flex-1">
                        <CardTitle className="text-base">{incident.title}</CardTitle>
                        <CardDescription className="text-xs">
                          {incident.description || "Keine Beschreibung"}
                        </CardDescription>
                      </div>
                      <Badge
                        variant="outline"
                        className={STATUS_COLORS[incident.status] || "bg-gray-100 text-gray-700"}
                      >
                        {STATUS_LABELS[incident.status] || incident.status}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    <div className="flex items-center gap-4">
                      <div className="flex items-center gap-1">
                        <AlertTriangle size={14} className={SEVERITY_COLORS[incident.severity] === "bg-red-100 text-red-700" ? "text-red-600" : "text-amber-600"} />
                        <span className="font-medium capitalize">
                          {incident.severity}
                        </span>
                      </div>
                      <div className="flex items-center gap-1">
                        <Clock size={14} />
                        <span className="text-xs text-muted-foreground">
                          Erkannt: {formatDateTime(incident.detectedAt)}
                        </span>
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div>
                        <span className="text-muted-foreground">Betroffene Patienten:</span>{" "}
                        <span className="font-medium">{incident.affectedPatientsCount ?? 0}</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Datenkategorien:</span>{" "}
                        <span className="font-medium">{incident.affectedDataCategories?.join(", ") || "-"}</span>
                      </div>
                    </div>
                    {incident.notificationDueAt && (
                      <div className="flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2 py-1">
                        <Clock size={14} className="text-amber-600" />
                        <span className="text-xs font-medium text-amber-700">
                          Meldung fällig: {timeUntilDeadline(incident.notificationDueAt)}
                        </span>
                      </div>
                    )}
                    {incident.notifiedAt && (
                      <p className="text-xs text-muted-foreground">
                        Gemeldet: {formatDateTime(incident.notifiedAt)}
                      </p>
                    )}
                    {incident.resolvedAt && (
                      <p className="text-xs text-muted-foreground">
                        Gelöst: {formatDateTime(incident.resolvedAt)}
                      </p>
                    )}
                  </CardContent>
                </Card>
              ))
            )}
          </div>
        )}
      </ScrollArea>
    </div>
  );
}
