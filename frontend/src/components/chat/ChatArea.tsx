import { FormEvent, memo, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Send, Lock, Wifi, WifiOff, Loader2, Settings } from "lucide-react";
import type { ConversationDetail, ConversationSummary, MessageAttachment, MessageItem } from "../../types/domain";
import type { Role } from "../../types/domain";
import { MessageBubble, DateSeparator } from "./MessageBubble";
import { ChatActionsMenu } from "../compliance/ChatActionsMenu";
import { Button } from "../ui/button";
import { ScrollArea } from "../ui/scroll-area";
import { Textarea } from "../ui/textarea";
import { cn } from "../../lib/utils";
import { formatPatientLabel, initialsFromLabel } from "./patientLabel";
import { FileUploadButton } from "./FileUploadButton";
import { FilePreview } from "./FilePreview";

interface ChatAreaProps {
  conversation: ConversationSummary | null;
  detail: ConversationDetail | null;
  messages: MessageItem[];
  counterpartAvatarUrl?: string | null;
  actorId: string;
  canSend: boolean;
  canPromote: boolean;
  canManageLegalHold: boolean;
  busy: boolean;
  isMobile: boolean;
  onBack?: () => void;
  onOpenSettings?: () => void;
  onSend: (body: string, files: File[]) => Promise<boolean> | boolean;
  onPromote: (messageId: string) => void;
  onLegalHold: (active: boolean) => void;
  onLoadMore?: () => void;
  onOpenAttachment?: (conversationId: string, attachment: MessageAttachment) => Promise<boolean>;
  hasMore: boolean;
  wsStatus: "connected" | "connecting" | "disconnected";
  viewerRole: Role;
}

type GroupedMessageItem =
  | { type: "date"; label: string }
  | { type: "message"; message: MessageItem };

function groupMessagesByDate(messages: MessageItem[]): GroupedMessageItem[] {
  const groups: Array<{ type: "date"; label: string } | { type: "message"; message: MessageItem }> = [];
  let currentDate = "";
  for (const msg of messages) {
    const dateStr = new Date(msg.createdAt).toLocaleDateString("de-DE", {
      weekday: "long",
      day: "numeric",
      month: "long",
    });
    if (dateStr !== currentDate) {
      currentDate = dateStr;
      groups.push({ type: "date", label: dateStr });
    }
    groups.push({ type: "message", message: msg });
  }
  return groups;
}

interface MessageListProps {
  grouped: GroupedMessageItem[];
  actorId: string;
  canPromote: boolean;
  onPromote: (messageId: string) => void;
  onOpenAttachment?: (conversationId: string, attachment: MessageAttachment) => Promise<boolean>;
}

const MessageList = memo(function MessageList({ grouped, actorId, canPromote, onPromote, onOpenAttachment }: MessageListProps) {
  return (
    <>
      {grouped.map((item, i) =>
        item.type === "date" ? (
          <DateSeparator key={`d-${i}`} date={item.label} />
        ) : (
          <MessageBubble
            key={item.message.id}
            message={item.message}
            isOwn={item.message.senderId === actorId}
            canPromote={canPromote}
            onPromote={onPromote}
            onOpenEncryptedAttachment={onOpenAttachment}
          />
        )
      )}
    </>
  );
});

function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  const now = new Date();
  const diffDays = Math.floor((now.getTime() - d.getTime()) / 86400000);
  if (diffDays === 0) return d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  if (diffDays === 1) return "Gestern";
  return d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
}

export function ChatArea({
  conversation,
  detail,
  messages,
  counterpartAvatarUrl = null,
  actorId,
  canSend,
  canPromote,
  canManageLegalHold,
  busy,
  isMobile,
  onBack,
  onOpenSettings,
  onSend,
  onPromote,
  onLegalHold,
  onLoadMore,
  onOpenAttachment,
  hasMore,
  wsStatus,
  viewerRole,
}: ChatAreaProps) {
  const [input, setInput] = useState("");
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const swipeStartX = useRef(0);
  const lastMessageScrollKeyRef = useRef<string | null>(null);
  const grouped = useMemo(() => groupMessagesByDate(messages), [messages]);

  useEffect(() => {
    if (!messages.length) {
      return;
    }
    const last = messages[messages.length - 1];
    if (!last) {
      return;
    }
    const scrollKey = `${last.id}:${last.createdAt}:${last.readBy.length}:${last.attachments?.length ?? 0}`;
    if (lastMessageScrollKeyRef.current === scrollKey) {
      return;
    }
    const behavior: ScrollBehavior = lastMessageScrollKeyRef.current ? "smooth" : "auto";
    lastMessageScrollKeyRef.current = scrollKey;
    endRef.current?.scrollIntoView?.({ behavior, block: "end" });
  }, [messages]);

  const restoreDraft = (body: string, files: File[]) => {
    if (body) {
      setInput((prev) => (prev ? prev : body));
    }
    if (files.length > 0) {
      setPendingFiles((prev) => (prev.length > 0 ? prev : files));
    }
  };

  const submitDraft = () => {
    const trimmed = input.trim();
    const files = pendingFiles;
    const hadDraft = trimmed.length > 0 || files.length > 0;
    if (!hadDraft) return;

    setInput("");
    setPendingFiles([]);
    setUploadError(null);

    void Promise.resolve(onSend(trimmed, files))
      .then((ok) => {
        if (ok === false) {
          restoreDraft(trimmed, files);
        }
      })
      .catch(() => {
        restoreDraft(trimmed, files);
      });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() && pendingFiles.length === 0) return;
    submitDraft();
  };

  // Empty state
  if (!conversation) {
    return (
      <div className="flex h-full flex-col items-center justify-center bg-gradient-to-br from-background via-background to-muted/25 px-8">
        <div className="mb-6 flex h-28 w-28 items-center justify-center rounded-3xl border border-border/80 bg-gradient-to-br from-primary/10 to-transparent shadow-sm">
          <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="hsl(var(--brand-primary))" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/></svg>
        </div>
        <h2 className="text-3xl font-heading font-bold tracking-tight text-foreground md:text-4xl">HeilKom Messenger</h2>
        <p className="mt-3 max-w-2xl text-center text-lg text-muted-foreground leading-relaxed">
          Wählen Sie eine Konversation aus der Liste, um die Kommunikation mit Ihren Patienten fortzusetzen.
        </p>
        <div className="mt-8 flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-6 py-2.5">
          <div className="h-2 w-2 rounded-full bg-emerald-500" />
          <span className="text-sm font-medium text-emerald-700">DSGVO-konform · Ende-zu-Ende verschlüsselt</span>
        </div>
      </div>
    );
  }

  const patientFacingFallback =
    (detail?.counterpartDisplayName || "").trim()
    || "Praxis";
  const displayTarget =
    viewerRole === "PATIENT"
      ? patientFacingFallback
      : ((conversation.patientDisplayName || "").trim() || conversation.patientId || conversation.id);
  const displayName = formatPatientLabel(displayTarget);
  const initials = initialsFromLabel(displayName);
  const wsInfo =
    wsStatus === "connected"
      ? { label: "Online", className: "bg-emerald-50 text-emerald-700 border-emerald-200", icon: <Wifi size={12} /> }
      : wsStatus === "connecting"
        ? { label: "Verbinde…", className: "bg-amber-50 text-amber-700 border-amber-200", icon: <Loader2 size={12} className="animate-spin" /> }
        : { label: "Offline · Polling", className: "bg-muted text-muted-foreground border-border", icon: <WifiOff size={12} /> };

  return (
    <div
      className="flex h-full flex-col bg-background"
      onTouchStart={(event) => {
        if (!isMobile || !onBack) return;
        swipeStartX.current = event.touches[0]?.clientX ?? 0;
      }}
      onTouchEnd={(event) => {
        if (!isMobile || !onBack) return;
        const endX = event.changedTouches[0]?.clientX ?? 0;
        const diff = endX - swipeStartX.current;
        if (swipeStartX.current < 40 && diff > 80) {
          onBack();
        }
      }}
    >
      {/* Chat Header */}
      <div className={cn("flex items-center gap-3 border-b border-border/70 bg-card/90 px-5 backdrop-blur", isMobile ? "py-2.5" : "py-3.5")}>
        {isMobile && onBack && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={onBack}
            className="h-8 w-8 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Zurück zur Liste"
          >
            <ArrowLeft size={22} />
          </Button>
        )}
        {counterpartAvatarUrl ? (
          <img
            src={counterpartAvatarUrl}
            alt={`Profilbild ${displayName}`}
            className={cn("shrink-0 rounded-full object-cover", isMobile ? "h-8 w-8" : "h-10 w-10")}
          />
        ) : (
          <div className={cn("flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-emerald-500 font-bold text-white", isMobile ? "h-8 w-8 text-xs" : "h-10 w-10 text-sm")}>
            {initials}
          </div>
        )}
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-[15px] font-bold text-foreground">{displayName}</h3>
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            {detail?.legalHold && (
              <span className="flex items-center gap-1 text-destructive">
                <Lock size={11} /> Legal Hold
              </span>
            )}
            {!detail?.legalHold && (
              <span>Zuletzt aktiv {formatRelativeTime(conversation.lastMessageAt)}</span>
            )}
          </p>
        </div>
        {canManageLegalHold && (
          <ChatActionsMenu
            legalHoldActive={detail?.legalHold ?? false}
            onLegalHold={onLegalHold}
            canManageLegalHold={canManageLegalHold}
          />
        )}
        {onOpenSettings && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={onOpenSettings}
            className="h-8 w-8 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Einstellungen"
          >
            <Settings size={16} />
          </Button>
        )}
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium",
            wsInfo.className
          )}
        >
          {wsInfo.icon}
          {wsInfo.label}
        </span>
      </div>

      {/* Messages */}
      <ScrollArea className="flex-1 bg-background [background-image:radial-gradient(circle_at_20%_50%,rgba(26,107,90,0.025),transparent_50%),radial-gradient(circle_at_80%_20%,rgba(99,102,241,0.015),transparent_45%)]">
        <div className="space-y-1 py-4">
          {hasMore && onLoadMore && (
            <div className="flex justify-center pb-2">
              <Button variant="outline" size="sm" className="rounded-full bg-card" onClick={onLoadMore} disabled={busy}>
                Ältere Nachrichten laden
              </Button>
            </div>
          )}
          {busy && grouped.length === 0 ? (
            <div className="space-y-3 px-5">
              {Array.from({ length: 4 }).map((_, index) => (
                <div
                  key={`msg-skeleton-${index}`}
                  className={cn(
                    "h-14 animate-pulse rounded-2xl border border-border/70 bg-muted/45",
                    index % 2 === 0 ? "mr-20" : "ml-20"
                  )}
                />
              ))}
            </div>
          ) : (
                    <MessageList
                      grouped={grouped}
                      actorId={actorId}
                      canPromote={canPromote}
                      onPromote={onPromote}
                      onOpenAttachment={onOpenAttachment}
                    />
          )}
          <div ref={endRef} />
        </div>
      </ScrollArea>

      {/* Input Bar */}
      {canSend && (
        <>
          <FilePreview
            files={pendingFiles}
            onRemove={(index) => setPendingFiles((prev) => prev.filter((_, fileIndex) => fileIndex !== index))}
          />
          <form onSubmit={handleSubmit} className="chat-input-bar flex items-end gap-2.5 border-t border-border/70 bg-card/95 px-4 py-3 backdrop-blur">
            <FileUploadButton
              onFilesSelected={(files) => {
                setPendingFiles((prev) => [...prev, ...files]);
                setUploadError(null);
              }}
              onError={(message) => setUploadError(message)}
            />
          <div className="flex-1">
            <Textarea
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onInput={(event) => {
                const target = event.currentTarget;
                target.style.height = "auto";
                target.style.height = `${Math.min(target.scrollHeight, 120)}px`;
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submitDraft();
                }
              }}
              placeholder="Nachricht schreiben…"
              aria-label="Nachricht eingeben"
              rows={1}
              className="min-h-10 max-h-[120px] resize-none rounded-xl border-border/70 bg-muted/35 px-3.5 py-2.5 text-sm placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
          <Button
            type="submit"
            disabled={(!input.trim() && pendingFiles.length === 0) || busy}
            aria-label="Nachricht senden"
            className={cn(
              "h-10 w-10 shrink-0 rounded-xl p-0 transition-colors",
              input.trim() || pendingFiles.length > 0
                ? "bg-primary text-primary-foreground hover:bg-primary/90"
                : "bg-muted text-muted-foreground"
            )}
          >
            <Send size={18} />
          </Button>
          </form>
          {uploadError && (
            <div className="border-t border-border/70 bg-card px-4 py-1.5 text-xs text-destructive">{uploadError}</div>
          )}
        </>
      )}
    </div>
  );
}
