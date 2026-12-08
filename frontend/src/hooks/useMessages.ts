import { useCallback, useState } from "react";
import { apiClient, ApiClientError, type AttachmentUploadItem } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { MessageAttachment, MessageItem } from "../types/domain";
import { formatUiError, toFriendlyError } from "../utils/errorMessages";

const createGeneratedId = (prefix: string): string =>
  `${prefix}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;

export function useMessages(token: string) {
  const { signOut, session } = useAuth();
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [cursor, setCursor] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const mapError = (exc: unknown): string => {
    if (exc instanceof ApiClientError) {
      if (exc.code === "message_body_required") {
        return "Bitte Nachrichtentext eingeben oder mindestens eine Datei anhängen. (Code: message_body_required)";
      }
      if (exc.code === "multipart_not_available") {
        return "Datei-Upload ist serverseitig nicht aktiviert. (Code: multipart_not_available)";
      }
      if (exc.code === "invalid_json") {
        return "Anfrage konnte nicht verarbeitet werden. Bitte Seite neu laden und erneut versuchen. (Code: invalid_json)";
      }
    }
    const friendly = toFriendlyError(exc, {
      fallback: "Nachrichten konnten nicht verarbeitet werden.",
      forbiddenMessage: "Kein Zugriff auf diese Nachricht.",
      expiredMessage: "Sitzung abgelaufen. Bitte erneut anmelden.",
      requestFailedMessage: "Verbindung zur API fehlgeschlagen.",
    });
    if ((exc instanceof ApiClientError) && (exc.status === 401 || exc.code === "token_expired")) {
      signOut();
    }
    return formatUiError(friendly);
  };

  const load = useCallback(
    async (conversationId: string, pageCursor?: string) => {
      try {
        const page = await apiClient.listMessages(token, conversationId, {
          limit: 50,
          cursor: pageCursor,
        });
        if (pageCursor) {
          setMessages((prev) => [...prev, ...page.items]);
        } else {
          setMessages(page.items);
        }
        setCursor(page.nextCursor);
      } catch (exc) {
        setError(mapError(exc));
      }
    },
    [token]
  );

  const send = useCallback(
    async (
      conversationId: string,
      body: string,
      files: File[] = [],
      options?: { optimisticBody?: string; attachmentUploads?: AttachmentUploadItem[] }
    ) => {
      setError(null);
      const messageId = createGeneratedId("msg");
      const trimmedBody = body.trim();
      const allowEmptyBody = files.length > 0 && trimmedBody.length === 0;
      const senderId = session?.actorId ?? "self";
      const optimisticBody = options?.optimisticBody ?? trimmedBody;

      const optimisticMessage: MessageItem = {
        id: messageId,
        conversationId,
        senderId,
        body: optimisticBody,
        createdAt: new Date().toISOString(),
        promotedToRecord: false,
        messageType: "TEXT",
        readBy: [],
        attachments: [],
      };
      setMessages((prev) => [...prev, optimisticMessage]);

      try {
        const created = await apiClient.addMessage(token, conversationId, {
          messageId,
          body: trimmedBody,
          allowEmptyBody,
        });
        setMessages((prev) =>
          prev.map((item) => (item.id === messageId ? { ...item, createdAt: created.createdAt } : item))
        );

        if (files.length > 0) {
          try {
            const uploads = options?.attachmentUploads ?? files.map((file) => ({ file }));
            const uploaded = await apiClient.uploadAttachments(token, conversationId, messageId, uploads);
            setMessages((prev) =>
              prev.map((item) =>
                item.id === messageId ? { ...item, attachments: uploaded.items ?? item.attachments } : item
              )
            );
          } catch (exc) {
            setError(mapError(exc));
          }
        }
        // Keep the UI snappy and reconcile with backend state in the background.
        void load(conversationId);
        return true;
      } catch (exc) {
        setMessages((prev) => prev.filter((item) => item.id !== messageId));
        setError(mapError(exc));
        return false;
      }
    },
    [token, load, session?.actorId]
  );

  const promote = useCallback(
    async (messageId: string, conversationId: string) => {
      setBusy(true);
      setError(null);
      try {
        await apiClient.promoteToRecord(token, messageId);
        await load(conversationId);
        return true;
      } catch (exc) {
        setError(mapError(exc));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [token, load]
  );

  const clear = useCallback(() => {
    setMessages([]);
    setCursor(undefined);
  }, []);

  const upsertRealtime = useCallback((message: MessageItem) => {
    setMessages((prev) => {
      const existingIndex = prev.findIndex((item) => item.id === message.id);
      if (existingIndex >= 0) {
        const next = [...prev];
        next[existingIndex] = { ...next[existingIndex], ...message };
        return next;
      }
      return [...prev, message].sort((a, b) => {
        if (a.createdAt === b.createdAt) {
          return a.id.localeCompare(b.id);
        }
        return a.createdAt.localeCompare(b.createdAt);
      });
    });
  }, []);

  const patchAttachments = useCallback((messageId: string, attachments: MessageAttachment[]) => {
    setMessages((prev) =>
      prev.map((item) =>
        item.id === messageId ? { ...item, attachments: attachments ?? item.attachments } : item
      )
    );
  }, []);

  const patchReadBy = useCallback((messageId: string, readerIds: string[]) => {
    setMessages((prev) =>
      prev.map((item) => {
        if (item.id !== messageId) {
          return item;
        }
        const merged = new Set([...(item.readBy ?? []), ...readerIds]);
        return { ...item, readBy: Array.from(merged).sort() };
      })
    );
  }, []);

  const markConversationRead = useCallback(
    async (conversationId: string) => {
      try {
        return await apiClient.markConversationRead(token, conversationId);
      } catch (exc) {
        setError(mapError(exc));
        return null;
      }
    },
    [token]
  );

  return {
    messages,
    cursor,
    busy,
    error,
    setError,
    load,
    send,
    promote,
    clear,
    upsertRealtime,
    patchAttachments,
    patchReadBy,
    markConversationRead,
  };
}
