import { FormEvent, useMemo, useState } from "react";
import { apiClient } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { DsarExport } from "../types/domain";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { ScrollArea } from "../components/ui/scroll-area";
import { toFriendlyError, type FriendlyError } from "../utils/errorMessages";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

const humanizeKey = (value: string): string =>
  value
    .replace(/_/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/\b\w/g, (match) => match.toUpperCase());

const renderCell = (value: unknown): string => {
  if (value === null || value === undefined) return "-";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value);
};

const downloadJson = (payload: DsarExport) => {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `dsar-${payload.tenantId}-${payload.patientId}.json`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
};

const SectionTable = ({
  title,
  rows,
  description,
}: {
  title: string;
  rows: Array<Record<string, unknown>>;
  description?: string;
}) => {
  if (rows.length === 0) {
    return (
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">Keine Einträge.</CardContent>
      </Card>
    );
  }

  const columns = Object.keys(rows[0] ?? {});

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-base">
          {title} <span className="text-sm font-normal text-muted-foreground">({rows.length})</span>
        </CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>
        <ScrollArea className="h-[260px] rounded-md border">
          <table className="min-w-full text-left text-xs">
            <thead className="sticky top-0 bg-muted/60 backdrop-blur">
              <tr>
                {columns.map((column) => (
                  <th key={column} className="border-b px-3 py-2 font-semibold text-foreground">
                    {humanizeKey(column)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr key={`${title}-${rowIndex}`} className="border-b last:border-b-0">
                  {columns.map((column) => (
                    <td key={`${title}-${rowIndex}-${column}`} className="align-top px-3 py-2 text-muted-foreground">
                      {renderCell(row[column])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </CardContent>
    </Card>
  );
};

export const ComplianceDsarPage = () => {
  const { session } = useAuth();
  useDocumentTitle("DSAR");
  if (!session) {
    return null;
  }

  const [patientId, setPatientId] = useState("");
  const [result, setResult] = useState<DsarExport | null>(null);
  const [error, setError] = useState<FriendlyError | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const data = await apiClient.dsarExport(session.token, patientId.trim());
      setResult(data);
    } catch (exc) {
      setError(
        toFriendlyError(exc, {
          fallback: "DSAR Export fehlgeschlagen.",
          forbiddenMessage: "Sie dürfen keinen DSAR-Export abrufen.",
          requestFailedMessage: "DSAR-Service derzeit nicht erreichbar.",
        })
      );
    } finally {
      setBusy(false);
    }
  };

  const stats = useMemo(() => {
    if (!result) {
      return null;
    }
    return [
      ["Konversationen", result.conversations?.length ?? 0],
      ["Nachrichten", result.messages.length],
      ["Anhänge", result.attachments?.length ?? 0],
      ["Lesebestätigungen", result.messageReads?.length ?? 0],
      ["Akteinträge", result.records.length],
      ["Einladungen", result.invitations?.length ?? 0],
      ["Audit-Events", result.auditEvents?.length ?? 0],
    ] as const;
  }, [result]);

  return (
    <section className="dsar-print-root space-y-4">
      <div className="no-print">
        <h2 className="text-2xl font-heading">DSAR Export</h2>
        <p className="text-sm text-muted-foreground">Auskunftserstellung für eine Patient-ID innerhalb des aktuellen Tenants.</p>
      </div>

      <Card className="no-print">
        <CardContent className="pt-6">
          <form className="flex flex-col gap-2 sm:flex-row" onSubmit={onSubmit}>
            <Input value={patientId} onChange={(event) => setPatientId(event.target.value)} placeholder="patientId" required />
            <Button type="submit" disabled={busy}>
              {busy ? "Lade Export…" : "DSAR Export laden"}
            </Button>
            {result && (
              <>
                <Button type="button" variant="outline" onClick={() => downloadJson(result)}>
                  JSON herunterladen
                </Button>
                <Button type="button" variant="outline" onClick={() => window.print()}>
                  Als PDF speichern
                </Button>
              </>
            )}
          </form>
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-md border border-destructive/25 bg-destructive/10 px-3 py-2">
          <p className="text-sm font-medium text-destructive">{error.message}</p>
          {error.code && <p className="mt-0.5 text-[11px] text-destructive/80">Code: {error.code}</p>}
        </div>
      )}

      {result && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Export-Metadaten</CardTitle>
              <CardDescription>
                Tenant: {result.tenantId} · Patient: {result.patientId}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
              {stats?.map(([label, value]) => (
                <div key={label} className="rounded-md border px-3 py-2">
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
                  <p className="mt-1 font-semibold text-foreground">{value}</p>
                </div>
              ))}
            </CardContent>
          </Card>

          <SectionTable title="Konversationen" rows={result.conversations ?? []} />
          <SectionTable title="Nachrichten" rows={result.messages as Array<Record<string, unknown>>} />
          <SectionTable title="Anhänge" rows={result.attachments ?? []} />
          <SectionTable title="Lesebestätigungen" rows={result.messageReads ?? []} />
          <SectionTable title="Akteinträge" rows={result.records as Array<Record<string, unknown>>} />
          <SectionTable title="Einladungen" rows={result.invitations ?? []} />
          <SectionTable title="Audit-Events" rows={result.auditEvents ?? []} />
        </>
      )}
    </section>
  );
};
