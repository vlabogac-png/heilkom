import { useEffect, useMemo, useState } from "react";
import type { ConversationSummary, Invitation } from "../../types/domain";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "../ui/dialog";
import { Input } from "../ui/input";
import { ScrollArea } from "../ui/scroll-area";
import { formatPatientLabel, initialsFromLabel } from "./patientLabel";

type NewConversationDialogProps = {
  open: boolean;
  busy?: boolean;
  conversations: ConversationSummary[];
  onCreate: (patientId: string, conversationId?: string) => Promise<boolean>;
  onClose: () => void;
};

type PatientOption = {
  patientId: string;
  label: string;
  hint: string;
  disabled?: boolean;
};

export const NewConversationDialog = ({
  open,
  busy = false,
  conversations,
  onCreate,
  onClose
}: NewConversationDialogProps) => {
  const { session } = useAuth();
  const [search, setSearch] = useState("");
  const [selectedPatientId, setSelectedPatientId] = useState<string | null>(null);
  const [invites, setInvites] = useState<Invitation[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !session) {
      return;
    }
    setLoading(true);
    setError(null);
    void (async () => {
      try {
        const items = await apiClient.listInvitations(session.token, { status: "OPEN", limit: 200 });
        setInvites(Array.isArray(items) ? items : []);
      } catch {
        setError("Einladungen konnten nicht geladen werden.");
      } finally {
        setLoading(false);
      }
    })();
  }, [open, session]);

  useEffect(() => {
    if (!open) {
      setSearch("");
      setSelectedPatientId(null);
      setError(null);
    }
  }, [open]);

  const options = useMemo(() => {
    const byPatientId = new Map<string, PatientOption>();

    for (const conversation of conversations) {
      const patientId = conversation.patientId;
      if (!patientId) {
        continue;
      }
      const conversationLabel = (conversation.patientDisplayName || "").trim() || formatPatientLabel(patientId);
      byPatientId.set(patientId, {
        patientId,
        label: conversationLabel,
        hint: "Bereits in Chats vorhanden",
      });
    }

    for (const invite of invites) {
      if (!invite.patientId) {
        continue;
      }
      const existing = byPatientId.get(invite.patientId);
      if (existing) {
        continue;
      }
      byPatientId.set(invite.patientId, {
        patientId: invite.patientId,
        label: invite.patientDisplayName || formatPatientLabel(invite.patientId),
        hint: "Aus offener Einladung",
      });
    }

    return Array.from(byPatientId.values()).sort((a, b) => a.label.localeCompare(b.label, "de"));
  }, [conversations, invites]);

  const filteredOptions = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) {
      return options;
    }
    return options.filter((entry) => {
      return (
        entry.label.toLowerCase().includes(query)
        || entry.patientId.toLowerCase().includes(query)
      );
    });
  }, [search, options]);

  const handleCreate = async () => {
    if (!selectedPatientId) {
      return;
    }
    setError(null);
    const ok = await onCreate(selectedPatientId);
    if (!ok) {
      setError("Konversation konnte nicht angelegt werden.");
      return;
    }
    onClose();
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) {
          onClose();
        }
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Neue Konversation</DialogTitle>
          <DialogDescription>
            Wählen Sie einen Patienten mit vorhandener `patientId`.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Patient suchen…"
            aria-label="Patient suchen"
            autoFocus
          />

          <ScrollArea className="max-h-72 rounded-md border">
            <div className="space-y-1 p-1.5">
              {loading && (
                <p className="px-2 py-3 text-sm text-muted-foreground">Lade Patienten…</p>
              )}
              {!loading && filteredOptions.length === 0 && (
                <p className="px-2 py-6 text-center text-sm text-muted-foreground">Keine auswählbaren Patienten gefunden.</p>
              )}
              {!loading && filteredOptions.map((entry) => {
                const active = selectedPatientId === entry.patientId;
                return (
                  <button
                    key={entry.patientId}
                    type="button"
                    disabled={entry.disabled}
                    onClick={() => setSelectedPatientId(entry.patientId)}
                    className={[
                      "flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left transition-colors",
                      active ? "bg-primary/10 ring-1 ring-primary/40" : "hover:bg-muted/60",
                      entry.disabled ? "cursor-not-allowed opacity-55" : ""
                    ].join(" ")}
                  >
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-emerald-500 text-xs font-bold text-white">
                      {initialsFromLabel(entry.label)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold">{entry.label}</p>
                      <p className="truncate text-xs text-muted-foreground">{entry.hint}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </ScrollArea>
          {error && <p className="text-sm font-medium text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Abbrechen
          </Button>
          <Button type="button" onClick={() => void handleCreate()} disabled={busy || !selectedPatientId}>
            Konversation anlegen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
