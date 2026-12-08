import { useEffect, useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";
import { Button } from "../ui/button";
import { Textarea } from "../ui/textarea";

interface LegalHoldDialogProps {
  open: boolean;
  patientName: string;
  targetActive: boolean;
  busy?: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => Promise<void> | void;
}

export function LegalHoldDialog({
  open,
  patientName,
  targetActive,
  busy = false,
  onClose,
  onConfirm,
}: LegalHoldDialogProps) {
  const [reason, setReason] = useState("");
  const requiresReason = targetActive;

  useEffect(() => {
    if (open) {
      setReason("");
    }
  }, [open, targetActive]);

  const handleConfirm = () => {
    if (requiresReason && !reason.trim()) {
      return;
    }
    void onConfirm(reason.trim());
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{targetActive ? "Legal Hold aktivieren" : "Legal Hold aufheben"}</DialogTitle>
          <DialogDescription>
            {targetActive
              ? `Aktivieren Sie Legal Hold für ${patientName}. Diese Konversation wird dann nicht automatisch gelöscht.`
              : `Legal Hold für ${patientName} wird aufgehoben. Automatische Retention-Regeln greifen danach wieder.`}
          </DialogDescription>
        </DialogHeader>

        {targetActive ? (
          <div className="space-y-2">
            <Textarea
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              rows={4}
              placeholder="Begründung für Legal Hold"
              aria-label="Begründung für Legal Hold"
              className="resize-none"
            />
            <p className="text-xs text-muted-foreground">Eine Begründung ist für die Aktivierung verpflichtend.</p>
          </div>
        ) : (
          <div className="rounded-lg border border-border/70 bg-muted/30 px-3 py-2 text-sm text-muted-foreground">
            Bitte bestätigen Sie die Aufhebung von Legal Hold.
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={busy || (requiresReason && !reason.trim())}
            className={targetActive ? "" : "bg-destructive text-destructive-foreground hover:bg-destructive/90"}
          >
            {targetActive ? "Legal Hold setzen" : "Legal Hold aufheben"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
