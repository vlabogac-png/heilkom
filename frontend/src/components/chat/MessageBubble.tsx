import { memo, useEffect, useState } from "react";
import { Check, CheckCheck, FileText, Loader2 } from "lucide-react";
import type { MessageAttachment, MessageItem } from "../../types/domain";
import { cn } from "../../lib/utils";
import { Button } from "../ui/button";
import { apiClient } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

const primarySurfaceStyle = {
  backgroundColor: "hsl(var(--brand-primary))",
  color: "hsl(var(--brand-primary-foreground))",
  borderColor: "hsl(var(--brand-primary) / 0.38)",
} as const;

const primaryMutedTextStyle = {
  color: "hsl(var(--brand-primary-foreground) / 0.78)",
} as const;

const accentSurfaceStyle = {
  backgroundColor: "hsl(var(--brand-accent))",
  color: "hsl(var(--brand-accent-foreground))",
  borderColor: "hsl(var(--brand-accent) / 0.4)",
} as const;

const accentMutedTextStyle = {
  color: "hsl(var(--brand-accent-foreground) / 0.78)",
} as const;

interface MessageBubbleProps {
  message: MessageItem;
  isOwn: boolean;
  canPromote: boolean;
  onPromote?: (messageId: string) => void;
  onOpenEncryptedAttachment?: (conversationId: string, attachment: MessageAttachment) => Promise<boolean>;
}

interface AttachmentTileProps {
  attachment: MessageAttachment;
  conversationId: string;
  isOwn: boolean;
  token: string;
  onOpenEncryptedAttachment?: (conversationId: string, attachment: MessageAttachment) => Promise<boolean>;
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}

function formatAttachmentSize(sizeBytes: number): string {
  if (sizeBytes >= 1024 * 1024) {
    return `${(sizeBytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${Math.max(1, Math.round(sizeBytes / 1024))} KB`;
}

function AttachmentTile({ attachment, conversationId, isOwn, token, onOpenEncryptedAttachment }: AttachmentTileProps) {
  const isEncrypted = !!attachment.encrypted;
  const isImage = !isEncrypted && attachment.mimeType.startsWith("image/");
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(isImage);
  const [loadFailed, setLoadFailed] = useState<boolean>(false);
  const bubbleStyle = isOwn ? primarySurfaceStyle : accentSurfaceStyle;
  const mutedTextStyle = isOwn ? primaryMutedTextStyle : accentMutedTextStyle;

  useEffect(() => {
    if (!isImage || !token) {
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    let objectUrl: string | null = null;

    setLoading(true);
    setLoadFailed(false);
    setImageUrl(null);

    void fetch(apiClient.attachmentUrl(attachment.id), {
      headers: {
        Authorization: `Bearer ${token}`,
      },
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error("attachment_load_failed");
        }
        const blob = await response.blob();
        objectUrl = URL.createObjectURL(blob);
        setImageUrl(objectUrl);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoadFailed(true);
          setImageUrl(null);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [attachment.id, isImage, token]);

  const openAttachment = async () => {
    if (isEncrypted && onOpenEncryptedAttachment) {
      setLoading(true);
      setLoadFailed(false);
      try {
        const ok = await onOpenEncryptedAttachment(conversationId, attachment);
        if (!ok) {
          throw new Error("encrypted_attachment_open_failed");
        }
      } catch {
        setLoadFailed(true);
      } finally {
        setLoading(false);
      }
      return;
    }
    if (!token) {
      setLoadFailed(true);
      return;
    }
    if (isImage && imageUrl) {
      window.open(imageUrl, "_blank", "noopener,noreferrer");
      return;
    }
    setLoading(true);
    setLoadFailed(false);
    try {
      const response = await fetch(apiClient.attachmentUrl(attachment.id), {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });
      if (!response.ok) {
        throw new Error("attachment_open_failed");
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      window.open(objectUrl, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
    } catch {
      setLoadFailed(true);
    } finally {
      if (!isImage) {
        setLoading(false);
      }
    }
  };

  if (isImage) {
    return (
      <button
        type="button"
        onClick={() => void openAttachment()}
        className="block text-left"
        aria-label={`Anhang öffnen: ${attachment.filename}`}
      >
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={attachment.filename}
            className="max-h-52 rounded-lg border border-border/60 object-cover"
            loading="lazy"
          />
        ) : (
          <div className="flex h-28 w-40 items-center justify-center rounded-lg border border-border/60 bg-muted/35 text-[11px] text-muted-foreground">
            {loading ? (
              <span className="inline-flex items-center gap-1.5">
                <Loader2 size={13} className="animate-spin" />
                Lädt Bild…
              </span>
            ) : (
              "Bild öffnen"
            )}
          </div>
        )}
        {loadFailed && <p className="mt-1 text-[11px] text-destructive">Anhang konnte nicht geladen werden.</p>}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={() => void openAttachment()}
      style={bubbleStyle}
      className={cn(
        "flex w-full items-center gap-2 rounded-lg border px-3 py-2 text-sm",
        isOwn ? "shadow-sm" : "shadow-sm"
      )}
      aria-label={`Anhang öffnen: ${attachment.filename}`}
    >
      {loading ? <Loader2 size={15} className="animate-spin" /> : <FileText size={15} />}
      <span className="max-w-[180px] truncate">{attachment.filename}</span>
      <span className="ml-auto text-[11px]" style={mutedTextStyle}>
        {formatAttachmentSize(attachment.sizeBytes)}
      </span>
      {loadFailed && <span className="text-[10px] text-destructive">Fehler</span>}
    </button>
  );
}

function MessageBubbleImpl({ message, isOwn, canPromote, onPromote, onOpenEncryptedAttachment }: MessageBubbleProps) {
  const { session } = useAuth();
  const token = session?.token ?? "";
  const hasCounterpartReadReceipt = message.readBy.some((readerId) => readerId !== message.senderId);
  const bubbleStyle = isOwn ? primarySurfaceStyle : accentSurfaceStyle;
  const metaTextStyle = isOwn ? primaryMutedTextStyle : accentMutedTextStyle;

  return (
    <div className={cn("flex px-5 py-[3px]", isOwn ? "justify-end" : "justify-start")}>
      <div
        style={bubbleStyle}
        className={cn(
          "group relative max-w-[70%] border px-3.5 py-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.12)]",
          isOwn
            ? "rounded-2xl rounded-br-[6px]"
            : "rounded-2xl rounded-bl-[6px]"
        )}
      >
        {/* Message text */}
        {!!message.body && <p className="whitespace-pre-wrap text-[14px] leading-relaxed tracking-[-0.005em]">{message.body}</p>}

        {/* Attachments */}
        {!!message.attachments?.length && (
          <div className={cn("mt-2 space-y-2", !message.body && "mt-0")}>
            {message.attachments.map((attachment) => (
              <AttachmentTile
                key={attachment.id}
                attachment={attachment}
                conversationId={message.conversationId}
                isOwn={isOwn}
                token={token}
                onOpenEncryptedAttachment={onOpenEncryptedAttachment}
              />
            ))}
          </div>
        )}

        {/* Timestamp + read status */}
        <div
          className="mt-1 flex items-center justify-end gap-1"
          style={metaTextStyle}
        >
          <span className="text-[10.5px]">{formatTime(message.createdAt)}</span>
          {isOwn && (
            hasCounterpartReadReceipt ? (
              <CheckCheck size={14} className="text-emerald-300" />
            ) : (
              <Check size={14} className="opacity-50" />
            )
          )}
        </div>

        {/* Promote action — only visible on hover for HP */}
        {canPromote && !message.promotedToRecord && onPromote && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onPromote(message.id)}
            className={cn(
              "absolute -top-2 h-6 rounded-md px-2 text-[11px] opacity-0 shadow-sm transition-opacity group-hover:opacity-100",
              isOwn ? "left-0 -translate-x-full pr-2" : "right-0 translate-x-full pl-2"
            )}
          >
            Akte
          </Button>
        )}

        {/* Promoted indicator */}
        {message.promotedToRecord && (
          <div className={cn(
            "mt-1 text-[10px] font-medium",
            isOwn ? "text-primary-foreground/50" : "text-muted-foreground"
          )}>
            ✓ In Akte übernommen
          </div>
        )}
      </div>
    </div>
  );
}

export const MessageBubble = memo(MessageBubbleImpl);
MessageBubble.displayName = "MessageBubble";

/* Date separator between message groups */
function DateSeparatorImpl({ date }: { date: string }) {
  return (
    <div className="flex justify-center py-3">
      <span className="rounded-full border bg-card px-3.5 py-1 text-[11px] font-medium text-muted-foreground shadow-sm">
        {date}
      </span>
    </div>
  );
}

export const DateSeparator = memo(DateSeparatorImpl);
DateSeparator.displayName = "DateSeparator";
