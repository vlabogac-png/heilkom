import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, apiClient } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  decryptEncryptedBody,
  decryptWrappedChannelKey,
  encryptPlaintextBody,
  generateStoredDeviceKeyRecord,
  importChannelKey,
  importStoredPrivateKey,
  isEncryptedMessageBody,
  type StoredDeviceKeyRecord,
} from "../utils/e2eCrypto";
import {
  clearStoredDeviceKeyRecord,
  loadStoredDeviceKeyRecord,
  saveStoredDeviceKeyRecord,
} from "../utils/e2eStorage";

type PreparedDevice = {
  record: StoredDeviceKeyRecord;
  privateKey: CryptoKey;
};

export function useConversationEncryption() {
  const { session } = useAuth();
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deviceKeyId, setDeviceKeyId] = useState<string | null>(null);
  const deviceRef = useRef<StoredDeviceKeyRecord | null>(null);
  const privateKeyRef = useRef<CryptoKey | null>(null);
  const ensureDevicePromiseRef = useRef<Promise<PreparedDevice | null> | null>(null);
  const channelKeysRef = useRef<Map<string, CryptoKey>>(new Map());
  const channelKeyLoadsRef = useRef<Map<string, Promise<CryptoKey | null>>>(new Map());
  const repairedConversationsRef = useRef<Set<string>>(new Set());

  const ensureDevice = useCallback(async (): Promise<PreparedDevice | null> => {
    if (!session) {
      return null;
    }
    if (deviceRef.current && privateKeyRef.current) {
      return { record: deviceRef.current, privateKey: privateKeyRef.current };
    }
    if (ensureDevicePromiseRef.current) {
      return ensureDevicePromiseRef.current;
    }

    ensureDevicePromiseRef.current = (async () => {
      let stored = loadStoredDeviceKeyRecord(session.tenantId, session.actorId);
      if (stored) {
        try {
          const imported = await importStoredPrivateKey(stored.privateKeyJwk);
          privateKeyRef.current = imported;
        } catch {
          clearStoredDeviceKeyRecord(session.tenantId, session.actorId);
          stored = null;
        }
      }

      if (!stored) {
        stored = await generateStoredDeviceKeyRecord();
        saveStoredDeviceKeyRecord(session.tenantId, session.actorId, stored);
        privateKeyRef.current = await importStoredPrivateKey(stored.privateKeyJwk);
      }

      await apiClient.setupEncryption(session.token, {
        keyId: stored.deviceKeyId,
        publicKeyPem: stored.publicKeyPem,
      });

      deviceRef.current = stored;
      setDeviceKeyId(stored.deviceKeyId);
      setReady(true);
      setError(null);

      return { record: stored, privateKey: privateKeyRef.current! };
    })().finally(() => {
      ensureDevicePromiseRef.current = null;
    });

    return ensureDevicePromiseRef.current;
  }, [session]);

  useEffect(() => {
    deviceRef.current = null;
    privateKeyRef.current = null;
    ensureDevicePromiseRef.current = null;
    channelKeysRef.current.clear();
    channelKeyLoadsRef.current.clear();
    repairedConversationsRef.current.clear();
    setReady(false);
    setError(null);
    setDeviceKeyId(null);

    if (!session) {
      return;
    }

    void ensureDevice().catch((exc: unknown) => {
      const message = exc instanceof Error ? exc.message : "Verschluesselung konnte nicht initialisiert werden";
      setError(message);
    });
  }, [ensureDevice, session]);

  const getConversationKey = useCallback(
    async (conversationId: string): Promise<CryptoKey | null> => {
      const cached = channelKeysRef.current.get(conversationId);
      if (cached) {
        return cached;
      }

      const pending = channelKeyLoadsRef.current.get(conversationId);
      if (pending) {
        return pending;
      }

      const loader = (async () => {
        if (!session) {
          return null;
        }

        const prepared = await ensureDevice();
        if (!prepared) {
          return null;
        }

        const wrapped = await apiClient.bootstrapConversationEncryption(session.token, conversationId, {
          deviceKeyId: prepared.record.deviceKeyId,
        });
        const rawKeyBase64 = await decryptWrappedChannelKey(wrapped.encryptedKey, prepared.privateKey);
        if (!repairedConversationsRef.current.has(conversationId)) {
          repairedConversationsRef.current.add(conversationId);
          void apiClient
            .repairConversationEncryption(session.token, conversationId, {
              deviceKeyId: prepared.record.deviceKeyId,
              rawKey: rawKeyBase64,
            })
            .catch(() => {
              repairedConversationsRef.current.delete(conversationId);
            });
        }
        const channelKey = await importChannelKey(rawKeyBase64);
        channelKeysRef.current.set(conversationId, channelKey);
        return channelKey;
        })()
        .catch((exc: unknown) => {
          const message =
            exc instanceof ApiClientError
              ? exc.code === "conversation_key_recovery_failed"
                ? "Verschluesselung konnte nicht wiederhergestellt werden. Bitte oeffnen Sie den Chat einmal auf einem bereits bekannten Geraet."
                : `Verschluesselung fehlgeschlagen (${exc.code})`
              : exc instanceof Error
                ? exc.message
                : "Verschluesselung fehlgeschlagen";
          setError(message);
          return null;
        })
        .finally(() => {
          channelKeyLoadsRef.current.delete(conversationId);
        });

      channelKeyLoadsRef.current.set(conversationId, loader);
      return loader;
    },
    [ensureDevice, session]
  );

  const encryptBody = useCallback(
    async (conversationId: string, plaintext: string): Promise<string> => {
      if (!plaintext.trim()) {
        return plaintext;
      }

      const channelKey = await getConversationKey(conversationId);
      if (!channelKey) {
        setError("Verschluesselung nicht verfuegbar");
        throw new Error("Verschluesselung nicht verfuegbar");
      }

      return encryptPlaintextBody(plaintext, channelKey);
    },
    [getConversationKey]
  );

  const decryptBody = useCallback(
    async (conversationId: string, body: string): Promise<string> => {
      if (!isEncryptedMessageBody(body)) {
        return body;
      }

      const channelKey = await getConversationKey(conversationId);
      if (!channelKey) {
        return "[Verschluesselte Nachricht konnte nicht geladen werden]";
      }

      try {
        return await decryptEncryptedBody(body, channelKey);
      } catch {
        return "[Verschluesselte Nachricht konnte nicht entschluesselt werden]";
      }
    },
    [getConversationKey]
  );

  return {
    ready,
    error,
    deviceKeyId,
    isEncryptedMessageBody,
    getConversationKey,
    encryptBody,
    decryptBody,
  };
}
