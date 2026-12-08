import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { hasPermission } from "../permissions";
import type { WsEvent } from "../types/domain";

import { useWebSocket } from "../hooks/useWebSocket";
import { useConversations } from "../hooks/useConversations";
import { useMessages } from "../hooks/useMessages";

import { ContactList } from "../components/chat/ContactList";
import { ChatArea } from "../components/chat/ChatArea";

import { formatPatientLabel } from "../components/chat/patientLabel";
import { LegalHoldDialog } from "../components/compliance/LegalHoldDialog";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { apiClient } from "../api/client";
import { useProtectedObjectUrl } from "../hooks/useProtectedObjectUrl";
import type { MessageAttachment, MessageItem } from "../types/domain";
import { useConversationEncryption } from "../hooks/useConversationEncryption";
import {
  decryptAttachmentBlob,
  decryptAttachmentMetadata,
  encryptAttachmentFile,
} from "../utils/e2eCrypto";

const OFFLINE_POLL_INTERVAL_MS = 5000;
const CONNECTED_SYNC_INTERVAL_MS = 2500;
const createGeneratedId = (prefix: string): string =>
  `${prefix}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;

function useIsMobile(breakpoint = 768) {
  const [isMobile, setIsMobile] = useState(() => {
    if (typeof window === "undefined") {
      return false;
    }
    return window.matchMedia(`(max-width: ${breakpoint - 1}px)`).matches;
  });

  useEffect(() => {
    const mediaQuery = window.matchMedia(`(max-width: ${breakpoint - 1}px)`);
    const handler = (event: MediaQueryListEvent) => {
      setIsMobile(event.matches);
    };
    setIsMobile(mediaQuery.matches);
    mediaQuery.addEventListener("change", handler);
    return () => mediaQuery.removeEventListener("change", handler);
  }, [breakpoint]);

  return isMobile;
}

export const ChatPage = () => {
  const { session } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  if (!session) return null;

  const isMobile = useIsMobile();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showLegalHoldDialog, setShowLegalHoldDialog] = useState(false);
  const [legalHoldTargetActive, setLegalHoldTargetActive] = useState(false);
  const [tenantLogoUrl, setTenantLogoUrl] = useState<string | null>(null);
  const selectedIdRef = useRef<string | null>(null);
  const previousSubRef = useRef<string | null>(null);
  const pendingReadSyncRef = useRef<number | null>(null);
  const tenantLogoImageUrl = useProtectedObjectUrl(tenantLogoUrl, session.token);
  const ownAvatarSource = session.avatarUrl ?? apiClient.meAvatarUrl();
  const preferredConversationId = useMemo(() => {
    const value = new URLSearchParams(location.search).get("conversation");
    return value ? value.trim() : null;
  }, [location.search]);

  // Permissions
  const isPatient = session.role === "PATIENT";
  const canSend = hasPermission(session, "chat:send");
  const canPromote = hasPermission(session, "record:promote");
  const canManageLegalHold = hasPermission(session, "legalhold:manage");

  // Hooks
  const convHook = useConversations(session.token);
  const msgHook = useMessages(session.token);
  const ownAvatarImageUrl = useProtectedObjectUrl(ownAvatarSource, session.token);
  const counterpartAvatarImageUrl = useProtectedObjectUrl(
    convHook.detail?.counterpartAvatarUrl ?? null,
    session.token
  );
  const { decryptBody, encryptBody, getConversationKey, error: encryptionError } = useConversationEncryption();
  const [displayMessages, setDisplayMessages] = useState<MessageItem[]>([]);

  // Keep ref in sync
  useEffect(() => {
    selectedIdRef.current = selectedId;
  }, [selectedId]);

  useEffect(() => {
    return () => {
      if (pendingReadSyncRef.current !== null) {
        window.clearTimeout(pendingReadSyncRef.current);
      }
    };
  }, []);

  // WS event handler
  const handleWsEvent = useCallback(
    (event: WsEvent) => {
      const activeId = selectedIdRef.current;
      if (event.type === "new_message") {
        if (activeId && event.conversationId === activeId && event.senderId) {
          msgHook.upsertRealtime({
            id: event.messageId,
            conversationId: event.conversationId,
            senderId: event.senderId,
            body: event.body ?? "",
            createdAt: event.createdAt ?? new Date().toISOString(),
            promotedToRecord: !!event.promotedToRecord,
            messageType: "TEXT",
            readBy: event.readBy ?? [],
            attachments: event.attachments ?? [],
          });
          // Reconcile in background in case the event was partial.
          window.setTimeout(() => {
            const selected = selectedIdRef.current;
            if (selected === event.conversationId) {
              void msgHook.load(selected);
            }
          }, 300);
          void convHook.loadDetail(activeId);
        }
        void convHook.loadList();
        return;
      }
      if (event.type === "message_attachments") {
        if (activeId && event.conversationId === activeId) {
          msgHook.patchAttachments(event.messageId, event.attachments ?? []);
        }
        void convHook.loadList();
        return;
      }
      if (event.type === "conversation_update" || event.type === "legal_hold_update") {
        if (activeId && event.conversationId === activeId) {
          void convHook.loadDetail(activeId);
        }
        void convHook.loadList();
        return;
      }
      if (event.type === "message_read" && activeId && event.conversationId === activeId) {
        msgHook.patchReadBy(event.messageId, event.readBy ?? []);
        void msgHook.load(activeId);
      }
    },
    [convHook.loadDetail, convHook.loadList, msgHook.load, msgHook.patchAttachments, msgHook.patchReadBy, msgHook.upsertRealtime]
  );

  const ws = useWebSocket({
    token: session.token,
    onEvent: handleWsEvent,
  });

  // Initial load
  useEffect(() => {
    void convHook.loadList().then((items) => {
      const preferred = preferredConversationId
        ? items.find((item) => item.id === preferredConversationId)
        : undefined;
      const candidate = preferred ?? items[0];
      if (candidate && !selectedIdRef.current) {
        setSelectedId(candidate.id);
      } else if (preferred && selectedIdRef.current !== preferred.id) {
        setSelectedId(preferred.id);
      }
    });
  }, [convHook.loadList, preferredConversationId]);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const branding = await apiClient.getTenantBranding(session.token);
        if (active) {
          setTenantLogoUrl(branding.logoUrl ?? null);
        }
      } catch {
        if (active) {
          setTenantLogoUrl(null);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [session.token]);

  // Load detail + messages when selection changes
  useEffect(() => {
    if (!selectedId) {
      msgHook.clear();
      setDisplayMessages([]);
      return;
    }
    void convHook.loadDetail(selectedId);
    void msgHook.load(selectedId);
  }, [selectedId, convHook.loadDetail, msgHook.load, msgHook.clear]);

  useEffect(() => {
    if (!selectedId) {
      setDisplayMessages([]);
      return;
    }

    let active = true;
    void Promise.all(
      msgHook.messages.map(async (message) => ({
        ...message,
        body: await decryptBody(message.conversationId, message.body),
        attachments: await Promise.all(
          (message.attachments ?? []).map(async (attachment) => {
            if (!attachment.encrypted || !attachment.encryptedMetadata) {
              return attachment;
            }
            const channelKey = await getConversationKey(message.conversationId);
            if (!channelKey) {
              return { ...attachment, filename: "Verschluesselter Anhang" };
            }
            try {
              const metadata = await decryptAttachmentMetadata(attachment.encryptedMetadata, channelKey);
              return {
                ...attachment,
                filename: metadata.filename,
                mimeType: metadata.mimeType,
                sizeBytes: metadata.sizeBytes,
              };
            } catch {
              return { ...attachment, filename: "Verschluesselter Anhang" };
            }
          })
        ),
      }))
    ).then((items) => {
      if (active) {
        setDisplayMessages(items);
      }
    });

    return () => {
      active = false;
    };
  }, [decryptBody, getConversationKey, msgHook.messages, selectedId]);

  // WS subscribe/unsubscribe
  useEffect(() => {
    if (ws.status !== "connected") return;
    const prev = previousSubRef.current;
    if (prev && prev !== selectedId) ws.unsubscribe(prev);
    if (selectedId) {
      ws.subscribe(selectedId);
      previousSubRef.current = selectedId;
    }
  }, [selectedId, ws.status, ws.subscribe, ws.unsubscribe]);

  // Realtime reconcile loop:
  // Even while WS is connected we do a very fast safety sync so messages never
  // depend solely on websocket delivery quirks in local/proxy setups.
  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    let inFlight = false;
    const intervalMs = ws.status === "connected" ? CONNECTED_SYNC_INTERVAL_MS : OFFLINE_POLL_INTERVAL_MS;

    const tick = () => {
      if (cancelled || inFlight) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      inFlight = true;
      void msgHook
        .load(selectedId)
        .finally(() => {
          inFlight = false;
        });
    };

    void convHook.loadDetail(selectedId);
    tick();
    const timer = window.setInterval(() => {
      tick();
    }, intervalMs);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [selectedId, ws.status, convHook.loadDetail, msgHook.load]);

  // Auto mark-read
  useEffect(() => {
    if (!selectedId) return;
    const hasUnread = msgHook.messages.some(
      (msg) => msg.senderId !== session.actorId && !msg.readBy.includes(session.actorId)
    );
    if (hasUnread) {
      void msgHook.markConversationRead(selectedId).then((result) => {
        if (!result) {
          return;
        }
        for (const messageId of result.messageIds) {
          msgHook.patchReadBy(messageId, [result.readerId]);
        }
        void Promise.all([msgHook.load(selectedId), convHook.loadList()]);
      });
      if (pendingReadSyncRef.current !== null) {
        window.clearTimeout(pendingReadSyncRef.current);
      }
      pendingReadSyncRef.current = window.setTimeout(() => {
        pendingReadSyncRef.current = null;
        void convHook.loadList();
      }, 350);
    }
  }, [convHook.loadList, msgHook, selectedId, session.actorId]);

  // Active conversation
  const activeConversation = useMemo(
    () => convHook.conversations.find((c) => c.id === selectedId) ?? null,
    [convHook.conversations, selectedId]
  );
  const totalUnread = useMemo(
    () =>
      convHook.conversations.reduce(
        (sum, conversation) => sum + Math.max(0, Number(conversation.unreadCount ?? 0)),
        0
      ),
    [convHook.conversations]
  );
  useDocumentTitle(totalUnread > 0 ? `(${totalUnread}) Chat` : "Chat");

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape" && isMobile && selectedId && !isPatient) {
        setSelectedId(null);
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        document.getElementById("chat-search-input")?.focus();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [isMobile, isPatient, selectedId]);

  // Error aggregation
  const error = convHook.error || msgHook.error || encryptionError;

  // Handlers
  const handleSend = async (body: string, files: File[]) => {
    if (!selectedId) return false;
    const encryptedBody = body.trim() ? await encryptBody(selectedId, body) : body;
    const channelKey = files.length > 0 ? await getConversationKey(selectedId) : null;
    if (files.length > 0 && !channelKey) {
      return false;
    }
    const attachmentUploads = channelKey
      ? await Promise.all(
          files.map(async (file) => {
            const encrypted = await encryptAttachmentFile(file, channelKey);
            return {
              file: new File([encrypted.blob], `${file.name}.enc`, { type: "application/octet-stream" }),
              encrypted: true,
              encryptedMetadata: encrypted.encryptedMetadata,
            };
          })
        )
      : undefined;
    const ok = await msgHook.send(selectedId, encryptedBody, files, {
      optimisticBody: body.trim(),
      attachmentUploads,
    });
    if (ok) {
      void convHook.loadList();
    }
    return ok;
  };

  const handleOpenAttachment = useCallback(
    async (conversationId: string, attachment: MessageAttachment) => {
      if (!attachment.encrypted || !attachment.encryptedMetadata) {
        return false;
      }
      const channelKey = await getConversationKey(conversationId);
      if (!channelKey) {
        return false;
      }
      const response = await fetch(apiClient.attachmentUrl(attachment.id), {
        headers: { Authorization: `Bearer ${session.token}` },
      });
      if (!response.ok) {
        return false;
      }
      const metadata = await decryptAttachmentMetadata(attachment.encryptedMetadata, channelKey);
      const encryptedBlob = await response.blob();
      const blob = await decryptAttachmentBlob(encryptedBlob, channelKey, metadata.mimeType);
      const objectUrl = URL.createObjectURL(blob);
      const canPreview = metadata.mimeType.startsWith("image/") || metadata.mimeType === "application/pdf";
      if (canPreview) {
        window.open(objectUrl, "_blank", "noopener,noreferrer");
        window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
        return true;
      }
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = metadata.filename;
      anchor.rel = "noopener noreferrer";
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
      return true;
    },
    [getConversationKey, session.token]
  );

  const handleLegalHold = (active: boolean) => {
    if (!selectedId) return;
    setLegalHoldTargetActive(active);
    setShowLegalHoldDialog(true);
  };

  const handleConfirmLegalHold = async (reason: string) => {
    if (!selectedId) return;
    await convHook.toggleLegalHold(selectedId, legalHoldTargetActive, legalHoldTargetActive ? reason : "");
    setShowLegalHoldDialog(false);
  };

  const handlePromote = async (messageId: string) => {
    if (!selectedId) return;
    await msgHook.promote(messageId, selectedId);
  };

  const handleSelectConversation = useCallback((id: string) => {
    setSelectedId(id);
  }, []);

  const handleOpenSettings = useCallback(() => {
    navigate("/app/settings");
  }, [navigate]);

  // Mobile: show either sidebar or chat
  const showSidebar = !isMobile || !selectedId;
  const showChat = !isMobile || !!selectedId;

  return (
    <div className="flex overflow-hidden bg-background" style={{ height: "var(--app-height)" }}>
      {/* Error toast */}
      {error && (
        <div className="fixed left-1/2 top-4 z-50 -translate-x-1/2">
          <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm font-medium text-destructive shadow-sm">
            {error}
          </div>
        </div>
      )}

      {/* Sidebar */}
      {showSidebar && !isPatient && (
        <div className={isMobile ? "w-full" : "w-[360px] shrink-0"}>
          <ContactList
            conversations={convHook.conversations}
            selectedId={selectedId}
            onSelect={handleSelectConversation}
            brandLogoUrl={tenantLogoImageUrl}
            actorId={session.actorId}
            actorDisplayName={session.displayName}
            actorAvatarUrl={ownAvatarImageUrl}
            actorRole={session.role}
            showActorId={session.role === "PRACTICE_ADMIN" || session.role === "DPO_AUDITOR"}
            busy={convHook.busy}
            error={convHook.error}
            wsStatus={ws.status}
          />
        </div>
      )}

      {/* Chat Area */}
      {showChat && (
        <div className="flex-1">
            <ChatArea
              conversation={activeConversation}
              detail={convHook.detail}
              messages={displayMessages}
            counterpartAvatarUrl={counterpartAvatarImageUrl}
            actorId={session.actorId}
            canSend={canSend}
            canPromote={canPromote}
            canManageLegalHold={canManageLegalHold}
            busy={convHook.busy || msgHook.busy}
            isMobile={isMobile}
            onBack={() => setSelectedId(null)}
            onOpenSettings={handleOpenSettings}
            onSend={handleSend}
            onPromote={handlePromote}
            onLegalHold={handleLegalHold}
             onLoadMore={
               msgHook.cursor && selectedId
                 ? () => void msgHook.load(selectedId, msgHook.cursor)
                 : undefined
             }
             onOpenAttachment={handleOpenAttachment}
             hasMore={!!msgHook.cursor}
            wsStatus={ws.status}
            viewerRole={session.role}
          />
        </div>
      )}

      <LegalHoldDialog
        open={showLegalHoldDialog}
        patientName={
          (activeConversation?.patientDisplayName || "").trim()
          || formatPatientLabel(activeConversation?.patientId || activeConversation?.id || "")
        }
        targetActive={legalHoldTargetActive}
        busy={convHook.busy}
        onClose={() => setShowLegalHoldDialog(false)}
        onConfirm={handleConfirmLegalHold}
      />
    </div>
  );
};
