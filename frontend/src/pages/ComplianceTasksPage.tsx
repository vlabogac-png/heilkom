import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { hasPermission } from "../permissions";
import type { RetentionTask } from "../types/domain";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Badge } from "../components/ui/badge";
import { toFriendlyError, type FriendlyError } from "../utils/errorMessages";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

const TASK_TYPE_LABELS: Record<string, string> = {
  CLASSIFY_REQUIRED: "Klassifizierung ausstehend",
  RETENTION_DUE: "Aufbewahrungsfrist fällig",
  LEGAL_HOLD_REVIEW: "Legal Hold prüfen",
};

const TASK_STATUS_LABELS: Record<string, string> = {
  PENDING: "Offen",
  DONE: "Erledigt",
  OVERDUE: "Überfällig",
};

const formatDateTime = (value: string): string => {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString("de-DE");
};

export const ComplianceTasksPage = () => {
  const { session } = useAuth();
  useDocumentTitle("Compliance");
  if (!session) {
    return null;
  }

  const [tasks, setTasks] = useState<RetentionTask[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<FriendlyError | null>(null);
  const canRun = hasPermission(session, "retention:run");
  const readForbidden = error?.code === "forbidden_purpose" || error?.code === "forbidden_role";

  const loadTasks = async () => {
    try {
      setTasks(await apiClient.listRetentionTasks(session.token));
      setStatus(null);
      setError(null);
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Retention-Aufgaben konnten nicht geladen werden.",
          forbiddenMessage: "Sie dürfen keine Retention-Aufgaben ansehen.",
          requestFailedMessage: "Retention-Service derzeit nicht erreichbar.",
        })
      );
    }
  };

  useEffect(() => {
    void loadTasks();
  }, []);

  const runRetention = async () => {
    try {
      const result = await apiClient.runRetention(session.token);
      setStatus(`Retention ausgeführt: ${result.deletedConversations} Konversationen, ${result.deletedRecordEntries} Akteneinträge.`);
      setError(null);
      await loadTasks();
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "Retention-Lauf fehlgeschlagen.",
          forbiddenMessage: "Sie dürfen keinen Retention-Lauf ausführen.",
          requestFailedMessage: "Retention-Lauf aktuell nicht möglich (Verbindungsproblem).",
        })
      );
    }
  };

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-2xl font-heading">Retention-Aufgaben</h2>
        <p className="text-sm text-muted-foreground">Offene Klassifizierungsaufgaben und Fristverstöße.</p>
      </div>
      {status && <p className="text-sm text-muted-foreground">{status}</p>}
      {error && (
        <div className="rounded-md border border-destructive/25 bg-destructive/10 px-3 py-2">
          <p className="text-sm font-medium text-destructive">{error.message}</p>
          {error.code && <p className="mt-0.5 text-[11px] text-destructive/80">Code: {error.code}</p>}
        </div>
      )}
      {!readForbidden && (
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" onClick={() => void loadTasks()}>
            Aktualisieren
          </Button>
          {canRun && (
            <Button type="button" onClick={() => void runRetention()}>
              Retention jetzt ausführen
            </Button>
          )}
        </div>
      )}

      <div className="space-y-2">
        {tasks.map((task) => (
          <Card key={task.id}>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">{TASK_TYPE_LABELS[task.task_type] ?? task.task_type}</CardTitle>
              <CardDescription>Konversation: {task.conversation_id}</CardDescription>
            </CardHeader>
            <CardContent className="flex items-center justify-between gap-3 text-sm">
              <span>Fällig: {formatDateTime(task.due_at)}</span>
              <Badge variant="secondary">{TASK_STATUS_LABELS[task.status] ?? task.status}</Badge>
            </CardContent>
          </Card>
        ))}
        {tasks.length === 0 && (
          <Card>
            <CardContent className="pt-6 text-sm text-muted-foreground">
              {readForbidden ? "Kein Zugriff auf Compliance-Tasks für den aktuellen Sitzungszweck." : "Keine offenen Tasks."}
            </CardContent>
          </Card>
        )}
      </div>
    </section>
  );
};
