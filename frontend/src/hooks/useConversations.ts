import { useCallback, useState } from "react";
import { apiClient, ApiClientError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { ConversationDetail, ConversationSummary } from "../types/domain";
import { formatUiError, toFriendlyError } from "../utils/errorMessages";

export function useConversations(token: string) {
  const { signOut } = useAuth();
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [cursor, setCursor] = useState<string | undefined>();
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const mapError = useCallback((exc: unknown): string => {
    const friendly = toFriendlyError(exc, {
      fallback: "Konversationen konnten nicht geladen oder aktualisiert werden.",
      forbiddenMessage: "Kein Zugriff auf diese Konversation.",
      expiredMessage: "Sitzung abgelaufen. Bitte erneut anmelden.",
      requestFailedMessage: "Verbindung zur API fehlgeschlagen.",
    });
    if ((exc instanceof ApiClientError) && (exc.status === 401 || exc.code === "token_expired")) {
      signOut();
    }
    return formatUiError(friendly);
  }, [signOut]);

  const loadList = useCallback(
    async (pageCursor?: string) => {
      try {
        const page = await apiClient.listConversations(token, { limit: 25, cursor: pageCursor });
        if (pageCursor) {
          setConversations((prev) => [...prev, ...page.items]);
        } else {
          setConversations(page.items);
        }
        setCursor(page.nextCursor);
        return page.items;
      } catch (exc) {
        setError(mapError(exc));
        return [];
      }
    },
    [mapError, token]
  );

  const loadDetail = useCallback(
    async (conversationId: string) => {
      try {
        const d = await apiClient.getConversation(token, conversationId);
        setDetail(d);
        return d;
      } catch (exc) {
        setError(mapError(exc));
        return null;
      }
    },
    [mapError, token]
  );

  const create = useCallback(
    async (conversationId: string, patientId: string) => {
      setBusy(true);
      setError(null);
      try {
        await apiClient.createConversation(token, { conversationId, patientId });
        await loadList();
        return true;
      } catch (exc) {
        setError(mapError(exc));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [mapError, token, loadList]
  );

  const toggleLegalHold = useCallback(
    async (conversationId: string, active: boolean, reason: string) => {
      setBusy(true);
      setError(null);
      try {
        await apiClient.setLegalHold(token, conversationId, {
          active,
          reason: active ? reason : "",
        });
        await Promise.all([loadDetail(conversationId), loadList()]);
        return true;
      } catch (exc) {
        setError(mapError(exc));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [mapError, token, loadDetail, loadList]
  );

  return {
    conversations,
    cursor,
    detail,
    error,
    busy,
    setError,
    loadList,
    loadDetail,
    create,
    toggleLegalHold,
  };
}
