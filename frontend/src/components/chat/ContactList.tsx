import { Search, Lock, Wifi, WifiOff, Loader2 } from "lucide-react";
import { memo, useMemo, useState } from "react";
import type { ConversationSummary, Role } from "../../types/domain";
import { BrandLogo } from "../branding/BrandLogo";
import { Badge } from "../ui/badge";
import { Input } from "../ui/input";
import { ScrollArea } from "../ui/scroll-area";
import { cn } from "../../lib/utils";
import { isEncryptedMessageBody } from "../../utils/e2eCrypto";
import { formatPatientLabel, initialsFromLabel } from "./patientLabel";

interface ContactListProps {
  conversations: ConversationSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  brandLogoUrl?: string | null;
  actorId: string;
  actorDisplayName?: string;
  actorAvatarUrl?: string | null;
  actorRole?: Role;
  showActorId?: boolean;
  busy?: boolean;
  error?: string | null;
  wsStatus?: "connected" | "connecting" | "disconnected";
}

const AVATAR_COLORS = [
  "from-orange-500 to-amber-500",
  "from-amber-500 to-orange-400",
  "from-amber-500 to-yellow-500",
  "from-fuchsia-500 to-violet-500",
  "from-cyan-500 to-emerald-500",
  "from-orange-500 to-red-500",
];

const ROLE_LABELS: Record<Role, string> = {
  PRACTITIONER: "Heilpraktiker",
  PATIENT: "Patient",
  PRACTICE_ADMIN: "Praxis-Admin",
  DPO_AUDITOR: "Datenschutz",
};

function getInitials(id: string): string {
  return initialsFromLabel(formatPatientLabel(id));
}

function getAvatarColor(id: string): string {
  if (!id) {
    return AVATAR_COLORS[0] ?? "from-orange-500 to-amber-500";
  }
  const idx = id.charCodeAt(0) % AVATAR_COLORS.length;
  return AVATAR_COLORS[idx] ?? AVATAR_COLORS[0] ?? "from-orange-500 to-amber-500";
}

function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffDays = Math.floor(diffMs / 86400000);
  const time = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  if (diffDays === 0) return time;
  if (diffDays === 1) return "Gestern";
  if (diffDays < 7) return d.toLocaleDateString("de-DE", { weekday: "short" });
  return d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" });
}

interface ContactRowProps {
  conversation: ConversationSummary;
  isActive: boolean;
  displayName: string;
  onSelect: (id: string) => void;
}

const ContactRow = memo(function ContactRow({
  conversation,
  isActive,
  displayName,
  onSelect,
}: ContactRowProps) {
  const initials = getInitials(displayName);
  const colorClass = getAvatarColor(displayName);
  const rawPreview = (conversation.lastMessagePreview || "").trim();
  const preview = isEncryptedMessageBody(rawPreview)
    ? "Verschluesselte Nachricht"
    : rawPreview;
  const showPreview = preview.length > 0;

  return (
    <button
      type="button"
      onClick={() => onSelect(conversation.id)}
      aria-selected={isActive}
      aria-label={`Konversation mit ${displayName}`}
      className={cn(
        "relative m-0 flex w-full appearance-none items-center gap-3 border-b border-border/65 px-4 py-3 text-left transition-all focus-visible:z-10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40",
        isActive ? "border-l-4 border-l-[hsl(var(--brand-primary))] bg-[hsl(var(--brand-primary)/0.14)] shadow-[inset_0_0_0_1px_hsl(var(--brand-primary)/0.18),0_0_20px_hsl(var(--brand-primary)/0.10)]" : "bg-transparent hover:bg-muted/25"
      )}
    >
      {isActive && (
        <span
          aria-hidden="true"
          className="absolute left-0 top-2.5 bottom-2.5 w-[4px] rounded-r-full bg-[hsl(var(--brand-primary))]"
        />
      )}
      <div
        className={cn(
          "flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-gradient-to-br text-[1.12rem] font-bold leading-none text-white shadow-[0_2px_4px_rgba(15,23,42,0.18)]",
          colorClass
        )}
      >
        {initials}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="min-h-[1rem] truncate text-[0.9rem] font-semibold tracking-[-0.01em] text-foreground">
            {displayName}
          </span>
          <span className={cn(
            "shrink-0 text-[0.82rem] font-medium",
            isActive ? "text-[hsl(var(--brand-primary))]" : "text-muted-foreground"
          )}>
            {formatRelativeTime(conversation.lastMessageAt)}
          </span>
        </div>
        <div className="mt-1 flex items-center justify-between">
          <span className={cn(
            "flex min-w-0 items-center gap-1.5 text-[0.8rem]",
            isActive ? "text-foreground/80" : "text-muted-foreground"
          )}>
            {conversation.legalHold && <Lock size={12} className="shrink-0 text-destructive" />}
            {showPreview && (
              <span className="truncate" title={preview}>
                {preview}
              </span>
            )}
          </span>
          {conversation.unreadCount && conversation.unreadCount > 0 ? (
            <span
              aria-label={`${conversation.unreadCount} ungelesene Nachricht${conversation.unreadCount === 1 ? "" : "en"}`}
              className="ml-3 inline-flex h-5 min-w-[1.5rem] shrink-0 items-center justify-center rounded-full bg-[hsl(var(--brand-primary))] px-1.5 text-[0.65rem] font-semibold leading-none text-primary-foreground"
            >
              {conversation.unreadCount}
            </span>
          ) : null}
        </div>
      </div>
    </button>
  );
});

export function ContactList({
  conversations,
  selectedId,
  onSelect,
  brandLogoUrl = null,
  actorId,
  actorDisplayName,
  actorAvatarUrl = null,
  actorRole = "PRACTITIONER",
  showActorId = false,
  busy = false,
  error = null,
  wsStatus = "connected",
}: ContactListProps) {
  const [search, setSearch] = useState("");

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    return conversations.filter((conversation) => {
      const rawLabel = conversation.patientId || conversation.id;
      const label = (conversation.patientDisplayName || "").trim() || formatPatientLabel(rawLabel);
      if (!query) {
        return true;
      }
      return label.toLowerCase().includes(query) || rawLabel.toLowerCase().includes(query);
    });
  }, [conversations, search]);

  const nameCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const conversation of filtered) {
      const rawLabel = conversation.patientId || conversation.id;
      const baseLabel = (conversation.patientDisplayName || "").trim() || formatPatientLabel(rawLabel);
      counts.set(baseLabel, (counts.get(baseLabel) ?? 0) + 1);
    }
    return counts;
  }, [filtered]);

  const nameIndices = useMemo(() => {
    const counters = new Map<string, number>();
    const indices = new Map<string, number>();
    for (const conversation of filtered) {
      const rawLabel = conversation.patientId || conversation.id;
      const baseLabel = (conversation.patientDisplayName || "").trim() || formatPatientLabel(rawLabel);
      if ((nameCounts.get(baseLabel) ?? 0) <= 1) {
        continue;
      }
      const next = (counters.get(baseLabel) ?? 0) + 1;
      counters.set(baseLabel, next);
      indices.set(conversation.id, next);
    }
    return indices;
  }, [filtered, nameCounts]);

  const statusBadge =
    wsStatus === "connected"
      ? { label: "Online", className: "bg-emerald-50 text-emerald-700 border-emerald-200", icon: <Wifi size={12} /> }
      : wsStatus === "connecting"
        ? { label: "Verbinde…", className: "bg-amber-50 text-amber-700 border-amber-200", icon: <Loader2 size={12} className="animate-spin" /> }
        : { label: "Offline · Polling", className: "bg-muted text-muted-foreground border-border", icon: <WifiOff size={12} /> };

  return (
    <div className="flex h-full min-h-0 flex-col border-r border-border/70 bg-card">
      {/* Header */}
      <div className="border-b border-border/70 px-5 pb-3 pt-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="min-w-0">
            <BrandLogo logoUrl={brandLogoUrl} size="md" />
          </div>
        </div>

        <div className="mb-2.5 flex items-center justify-between">
          <Badge variant="outline" className={cn("rounded-full text-[10px] font-medium", statusBadge.className)}>
            <span className="mr-1.5 inline-flex">{statusBadge.icon}</span>
            {statusBadge.label}
          </Badge>
          {busy && (
            <span className="inline-flex items-center text-xs text-muted-foreground">
              <Loader2 size={12} className="mr-1.5 animate-spin" />
              Lade…
            </span>
          )}
        </div>

        {/* Search */}
        <div className="relative">
          <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input
            id="chat-search-input"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Patienten suchen…"
            aria-label="Konversationen suchen"
            className="h-10 rounded-xl border-border/70 bg-muted/45 pl-10 text-[0.96rem] placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring"
          />
        </div>
      </div>

      {/* Contact List */}
      <ScrollArea className="flex-1">
        <div aria-label="Konversationen" className="pb-3">
          {error && (
            <div className="mx-4 my-2.5 rounded-lg border border-destructive/25 bg-destructive/10 px-2.5 py-2 text-xs font-medium text-destructive">
              {error}
            </div>
          )}
          {busy && filtered.length === 0 && (
            <div>
              {Array.from({ length: 6 }).map((_, index) => (
                <div key={`skeleton-${index}`} className="flex items-center gap-3 border-b border-border/60 px-4 py-3">
                  <div className="h-11 w-11 animate-pulse rounded-full bg-muted" />
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="h-3.5 w-32 animate-pulse rounded bg-muted" />
                    <div className="h-2.5 w-20 animate-pulse rounded bg-muted" />
                  </div>
                  <div className="h-3.5 w-8 animate-pulse rounded bg-muted" />
                </div>
              ))}
            </div>
          )}
          {filtered.map((conversation) => {
            const rawLabel = conversation.patientId || conversation.id;
            const baseDisplayName =
              (conversation.patientDisplayName || "").trim() || formatPatientLabel(rawLabel);
            const duplicateIndex = nameIndices.get(conversation.id);
            const displayName = duplicateIndex
              ? `${baseDisplayName} #${duplicateIndex}`
              : baseDisplayName;
            return (
              <ContactRow
                key={conversation.id}
                conversation={conversation}
                isActive={conversation.id === selectedId}
                displayName={displayName}
                onSelect={onSelect}
              />
            );
          })}
          {!busy && filtered.length === 0 && (
            <div className="px-6 py-14 text-center">
              <p className="text-sm font-semibold text-foreground">Noch keine Konversationen</p>
              <p className="mt-1 text-xs text-muted-foreground">
                Laden Sie einen Patienten ein.
              </p>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Footer — current user */}
      <div className="flex items-center gap-2.5 border-t border-border px-5 py-4">
        {actorAvatarUrl ? (
          <img
            src={actorAvatarUrl}
            alt="Profilbild"
            className="h-8 w-8 rounded-full object-cover"
          />
        ) : (
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-500 text-[0.72rem] font-bold text-white">
            {getInitials((actorDisplayName || "").trim() || formatPatientLabel(actorId))}
          </div>
        )}
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-foreground">
            {(actorDisplayName || "").trim() || (showActorId ? formatPatientLabel(actorId) : ROLE_LABELS[actorRole])}
          </p>
          <p className="text-xs text-muted-foreground">{showActorId ? actorId : "Online"}</p>
        </div>
        <div className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
      </div>
    </div>
  );
}
